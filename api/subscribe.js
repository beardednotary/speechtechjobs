// POST /api/subscribe — every signup form on the site posts here instead of
// straight to Brevo, so the Brevo form endpoints are no longer public.
//
// Each request must carry a Cloudflare Turnstile token, which is verified
// server side before anything reaches Brevo. This stops scripted
// "subscription bombing" (bots submitting other people's work addresses).
//
//   kind=newsletter -> Brevo double opt-in (confirmation email, then list)
//   kind=employer   -> contact added to the employer list + email to the owner
//
// Environment variables (Vercel -> Project -> Settings -> Environment Variables).
// None of these go in the repo; it is public.
//   TURNSTILE_SECRET_KEY        required
//   BREVO_API_KEY               required
//   BREVO_NEWSLETTER_LIST_ID    required (number)
//   BREVO_DOI_TEMPLATE_ID       required (number; a Brevo double opt-in template)
//   BREVO_EMPLOYER_LIST_ID      required (number)
//   BREVO_DOI_REDIRECT_URL      optional, default https://speechtechjobs.com/thanks-newsletter
//   LEAD_NOTIFY_TO              optional; where employer leads are emailed
//   BREVO_SENDER_EMAIL          optional; verified Brevo sender for that email
//   ALLOWED_ORIGINS             optional, comma-separated; default https://speechtechjobs.com
//   TURNSTILE_HOSTNAMES         optional, comma-separated; default speechtechjobs.com

const BREVO = 'https://api.brevo.com/v3';
const EMAIL_RE = /^[^\s@<>()[\]\\,;:"]+@[^\s@<>()[\]\\,;:"]+\.[A-Za-z]{2,}$/;

function list(v, fallback) {
  return (v || fallback).split(',').map((s) => s.trim()).filter(Boolean);
}

function clean(v, max) {
  return typeof v === 'string' ? v.replace(/[\u0000-\u001f\u007f]+/g, ' ').trim().slice(0, max) : '';
}

function escapeHtml(s) {
  return s.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

// Brevo IDs must be sent as numbers. Accept "3", " 3 " or "#3" (as the Brevo UI shows it).
function brevoId(name) {
  const m = /^\s*#?\s*(\d+)\s*$/.exec(String(process.env[name] || ''));
  return m ? Number(m[1]) : null;
}

function reply(res, status, success, message) {
  res.setHeader('Cache-Control', 'no-store');
  return res.status(status).json({ success, message });
}

async function brevo(path, body) {
  const r = await fetch(BREVO + path, {
    method: 'POST',
    headers: { 'api-key': process.env.BREVO_API_KEY, 'content-type': 'application/json', accept: 'application/json' },
    body: JSON.stringify(body),
  });
  let data = null;
  try { data = await r.json(); } catch (_) { /* 201/204 may have no body */ }
  return { ok: r.ok, status: r.status, data };
}

async function verifyTurnstile(token, ip, expectedAction) {
  const form = new URLSearchParams({ secret: process.env.TURNSTILE_SECRET_KEY, response: token });
  if (ip) form.set('remoteip', ip);
  const r = await fetch('https://challenges.cloudflare.com/turnstile/v0/siteverify', { method: 'POST', body: form });
  const d = await r.json();
  if (!d.success) return false;
  if (!list(process.env.TURNSTILE_HOSTNAMES, 'speechtechjobs.com').includes(d.hostname)) return false;
  return !d.action || d.action === expectedAction;
}

module.exports = async function handler(req, res) {
  if (req.method !== 'POST') {
    res.setHeader('Allow', 'POST');
    return reply(res, 405, false, 'Method not allowed.');
  }

  const required = ['TURNSTILE_SECRET_KEY', 'BREVO_API_KEY', 'BREVO_NEWSLETTER_LIST_ID', 'BREVO_DOI_TEMPLATE_ID', 'BREVO_EMPLOYER_LIST_ID'];
  const missing = required.filter((k) => !process.env[k]);
  if (missing.length) {
    console.error('subscribe: missing env vars:', missing.join(', '));
    return reply(res, 500, false, 'Signup is temporarily unavailable. Please try again later.');
  }
  const ids = {
    newsletterList: brevoId('BREVO_NEWSLETTER_LIST_ID'),
    doiTemplate: brevoId('BREVO_DOI_TEMPLATE_ID'),
    employerList: brevoId('BREVO_EMPLOYER_LIST_ID'),
  };
  const badIds = ['BREVO_NEWSLETTER_LIST_ID', 'BREVO_DOI_TEMPLATE_ID', 'BREVO_EMPLOYER_LIST_ID']
    .filter((k) => brevoId(k) === null)
    .map((k) => `${k}=${JSON.stringify(process.env[k])}`);
  if (badIds.length) {
    console.error('subscribe: these env vars must be plain numbers (e.g. 3):', badIds.join(', '));
    return reply(res, 500, false, 'Signup is temporarily unavailable. Please try again later.');
  }

  const origin = req.headers.origin;
  if (origin && !list(process.env.ALLOWED_ORIGINS, 'https://speechtechjobs.com').includes(origin)) {
    return reply(res, 403, false, 'Forbidden.');
  }

  const b = req.body && typeof req.body === 'object' ? req.body : {};
  const kind = b.kind === 'employer' ? 'employer' : 'newsletter';
  const email = clean(b.email, 254).toLowerCase();
  const token = clean(b.token, 4096);

  // Honeypot: real people never fill this hidden field. Pretend it worked.
  if (clean(b.hp, 200)) return reply(res, 200, true, 'OK');

  if (!EMAIL_RE.test(email)) return reply(res, 400, false, 'Please enter a valid email address.');
  if (!token) return reply(res, 400, false, 'Please complete the verification and try again.');

  const ip = clean(String(req.headers['x-forwarded-for'] || ''), 100).split(',')[0].trim();
  let human = false;
  try {
    human = await verifyTurnstile(token, ip, kind);
  } catch (err) {
    console.error('subscribe: turnstile verify failed', err);
    return reply(res, 502, false, 'Verification is unavailable right now. Please try again.');
  }
  if (!human) return reply(res, 400, false, "We couldn't verify this request. Please refresh the page and try again.");

  try {
    if (kind === 'newsletter') {
      const r = await brevo('/contacts/doubleOptinConfirmation', {
        email,
        includeListIds: [ids.newsletterList],
        templateId: ids.doiTemplate,
        redirectionUrl: process.env.BREVO_DOI_REDIRECT_URL || 'https://speechtechjobs.com/thanks-newsletter',
      });
      if (!r.ok) {
        console.error('subscribe: brevo DOI error', r.status, r.data);
        return reply(res, 502, false, 'Something went wrong. Please try again.');
      }
      return reply(res, 200, true, 'Check your inbox to confirm.');
    }

    // Employer inquiry.
    const company = clean(b.company, 200);
    const focus = clean(b.focus, 200);
    const message = clean(b.message, 1000);
    const summary = [company && `Company: ${company}`, focus && `Focus: ${focus}`, message].filter(Boolean).join(' | ');
    const contact = { email, listIds: [ids.employerList], updateEnabled: true };
    let r = await brevo('/contacts', summary ? { ...contact, attributes: { OPTIONAL_MESSAGE: summary } } : contact);
    if (!r.ok && summary && r.status === 400) {
      // The attribute may not exist in this Brevo account; keep the lead anyway.
      console.warn('subscribe: retrying employer contact without attributes', r.data);
      r = await brevo('/contacts', contact);
    }
    if (!r.ok) {
      console.error('subscribe: brevo contact error', r.status, r.data);
      return reply(res, 502, false, 'Something went wrong. Please try again.');
    }

    if (process.env.LEAD_NOTIFY_TO && process.env.BREVO_SENDER_EMAIL) {
      const rows = [['Email', email], ['Company', company], ['Focus', focus], ['Message', message], ['Page', clean(b.page, 200)]]
        .filter(([, v]) => v)
        .map(([k, v]) => `<tr><td style="padding:4px 12px 4px 0;color:#737373;">${k}</td><td style="padding:4px 0;">${escapeHtml(v)}</td></tr>`)
        .join('');
      const n = await brevo('/smtp/email', {
        sender: { email: process.env.BREVO_SENDER_EMAIL, name: 'SpeechTechJobs' },
        to: [{ email: process.env.LEAD_NOTIFY_TO }],
        replyTo: { email },
        subject: `New employer inquiry${company ? `: ${company}` : ''}`,
        htmlContent: `<p>New employer inquiry from speechtechjobs.com</p><table>${rows}</table>`,
      });
      if (!n.ok) console.error('subscribe: lead notification failed', n.status, n.data); // the lead is already saved
    }
    return reply(res, 200, true, "Thanks, we'll be in touch by email.");
  } catch (err) {
    console.error('subscribe: unexpected error', err);
    return reply(res, 502, false, 'Something went wrong. Please try again.');
  }
};
