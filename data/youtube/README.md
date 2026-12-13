# SpeechTechJobs YouTube: production checklist

A faceless channel of slideshow videos. Claude Design makes the slides and ElevenLabs reads
the narration. The channel's job is to get people onto the newsletter and starter-kit lists,
not to earn ad money.

## Per video

1. **Slides:** paste the script's Claude Design prompt. Slides are 1920×1080 (16:9). Ask for
   the thumbnail at 1280×720 too.
2. **Narration:** in ElevenLabs, make **one clip per slide** from the slide's paragraph.
   Each slide then lasts exactly as long as its clip, and a fix means redoing one clip,
   not the whole video.
   - Use the same voice and settings in every video. The voice becomes the channel's
     identity.
   - Play every clip once and check it against the script's "Pronunciation checks" list.
     Your viewers work in speech, so a mispronounced term costs you more than usual.
   - For commercial use you need a paid ElevenLabs plan. The free plan requires
     attribution and doesn't allow commercial use.
3. **Edit** in CapCut, DaVinci Resolve or Canva. Drop the slides and clips in order and
   add a slow zoom (5–10%) or a simple build so the screen never sits still for more than
   about 8 seconds. Burn captions in: much of the audience is in Europe, and many of them
   are not native English speakers.
4. **Upload:** paste the script's title, description and tags. After the edit, add
   chapters (`0:00 ...`) to the description using the real times. YouTube needs the first
   chapter at 0:00 and at least 3 chapters.
5. **AI labels:** when YouTube asks about altered or synthetic content, answer "No" for an
   AI narrator over slides. You only need to disclose realistic content that could
   mislead, such as a cloned voice of a real person. Paste this at the end of every
   description:
   "Narration voice generated with ElevenLabs."
6. **Short:** make the script's Shorts cut as a vertical video (1080×1920), 30–50 seconds,
   from 3–4 of its slides. Post it 2–3 days after the long video.
7. **Pin a comment** that repeats the newsletter link and the question from the end of
   the video.

## Links (always UTM'd)

`utm_source=youtube&utm_medium=video&utm_campaign=yt-NN-slug`. Every script below
has its links built already. In GA4, filter on session source = youtube.

## Measure (YouTube Studio, after 7 and 28 days)

- **Impressions click-through rate:** if it's under about 3%, the fix is the title or
  thumbnail.
- **Average percentage viewed and the retention curve:** a steep drop in the first
  30 seconds means the hook is weak.
- **Traffic source = YouTube search:** this is what keeps a slideshow channel growing.
- **GA4 `sign_up` with source = youtube:** this is the number that counts.
