/*
 * SpeechTechJobs signup forms.
 *
 * Every form with a data-signup attribute ("newsletter" or "employer") is
 * protected by Cloudflare Turnstile and submitted to /api/subscribe, which
 * verifies the token before anything reaches Brevo.
 *
 * Form attributes:
 *   data-signup     "newsletter" | "employer"   (required)
 *   data-placement  sent to GA4 with the event, e.g. "digest_top"
 *   data-redirect   page to open after success, e.g. "/thanks-newsletter"
 *   data-thanks     optional success message shown in place of the form
 */
(function () {
  var SITE_KEY = '0x4AAAAAAGXiac08MxycOmM1';
  var VERIFY_TIMEOUT_MS = 20000;

  var forms = Array.prototype.slice.call(document.querySelectorAll('form[data-signup]'));
  if (!forms.length) return;

  var widgets = []; // parallel to forms: { id, resolve, reject }

  function track(name, params) {
    if (typeof window.gtag === 'function') window.gtag('event', name, params);
  }

  function widgetFor(f) {
    return widgets[forms.indexOf(f)];
  }

  window.stjTurnstileReady = function () {
    forms.forEach(function (f, i) {
      var box = document.createElement('div');
      box.className = 'stj-turnstile';
      f.insertAdjacentElement('afterend', box);
      var w = { id: null, resolve: null, reject: null };
      w.id = window.turnstile.render(box, {
        sitekey: SITE_KEY,
        action: f.getAttribute('data-signup') === 'employer' ? 'employer' : 'newsletter',
        appearance: 'interaction-only', // invisible unless Cloudflare needs a click
        execution: 'execute',           // runs on submit, not on page load
        callback: function (token) {
          if (w.resolve) w.resolve(token);
          w.resolve = w.reject = null;
        },
        'error-callback': function () {
          if (w.reject) w.reject(new Error('verify'));
          w.resolve = w.reject = null;
          return true;
        },
        'expired-callback': function () {
          window.turnstile.reset(w.id);
        }
      });
      widgets[i] = w;
    });
  };

  var s = document.createElement('script');
  s.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit&onload=stjTurnstileReady';
  s.async = true;
  s.defer = true;
  document.head.appendChild(s);

  function getToken(f) {
    return new Promise(function (resolve, reject) {
      var w = widgetFor(f);
      if (!w || !window.turnstile) return reject(new Error('verify'));
      var existing = window.turnstile.getResponse(w.id);
      if (existing) return resolve(existing);
      var timer = setTimeout(function () {
        w.resolve = w.reject = null;
        reject(new Error('verify'));
      }, VERIFY_TIMEOUT_MS);
      w.resolve = function (t) { clearTimeout(timer); resolve(t); };
      w.reject = function (e) { clearTimeout(timer); reject(e); };
      window.turnstile.execute(w.id);
    });
  }

  forms.forEach(function (f) {
    f.addEventListener('submit', function (e) {
      e.preventDefault();
      var kind = f.getAttribute('data-signup') === 'employer' ? 'employer' : 'newsletter';
      var placement = f.getAttribute('data-placement') || 'other';
      var btn = f.querySelector('[type="submit"]');
      var label = btn ? btn.textContent : '';
      if (btn) { btn.disabled = true; btn.textContent = 'Submitting…'; }

      function val(name) {
        var el = f.querySelector('[name="' + name + '"]');
        return el ? el.value : '';
      }

      function fail(msg) {
        if (btn) { btn.disabled = false; btn.textContent = label; }
        var w = widgetFor(f);
        if (w && window.turnstile) window.turnstile.reset(w.id);
        window.alert(msg || 'Something went wrong. Please try again.');
      }

      getToken(f)
        .then(function (token) {
          return fetch('/api/subscribe', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              kind: kind,
              email: val('EMAIL'),
              company: val('COMPANY:name'),
              focus: val('COMPANY:industry'),
              message: val('OPTIONAL_MESSAGE'),
              hp: val('email_address_check'),
              placement: placement,
              page: window.location.pathname,
              token: token
            })
          }).then(function (r) {
            return r.json().catch(function () { return { success: false }; });
          });
        })
        .then(function (d) {
          if (!d || !d.success) return fail(d && d.message);
          if (kind === 'employer') {
            track('generate_lead', { method: 'employer_form', placement: placement });
          } else {
            track('sign_up', { method: 'newsletter', placement: placement });
          }
          var to = f.getAttribute('data-redirect');
          if (to) { window.location.href = to; return; }
          var thanks = f.getAttribute('data-thanks') ||
            (kind === 'employer' ? 'Thanks — we’ll be in touch by email.' : 'Thanks — check your inbox to confirm.');
          var p = document.createElement('p');
          p.style.cssText = 'margin:0;font-weight:600;';
          p.textContent = thanks;
          f.innerHTML = '';
          f.appendChild(p);
        })
        .catch(function (err) {
          fail(err && err.message === 'verify'
            ? 'We couldn’t confirm you’re not a bot. Please try again; an ad blocker can cause this.'
            : null);
        });
    });
  });
})();
