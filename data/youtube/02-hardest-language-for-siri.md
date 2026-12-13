# YouTube 02: Which language is hardest for a voice assistant?

Source: the 2026-12-10 carousel (data/email/2026-12-10-carousel.md), which was built from
Apple's 8 Global Siri Language Engineer roles in Barcelona (digest #15). On YouTube this
topic can reach language fans, not only people working in speech, so it has the widest
pull of the three videos.

The narration says "Apple recently posted", not "is hiring", so the video still holds up
after the roles close.
Narration ≈ 900 words, about 6 minutes.

**Rule for foreign words:** the narrator does not pronounce any example word whose
meaning depends on sounds an English voice can't make (Finnish vowel length, Danish stød,
Norwegian pitch, Polish clusters). The slide shows the word and the narration refers to
"the word on screen". If you want viewers to hear these words, make a separate short clip
for each one with an ElevenLabs voice set to that language and drop it into the edit. Have
a native speaker check it before you publish. This channel's viewers will notice
mistakes.

---------------------------------------------------------------------------
UPLOAD DETAILS
---------------------------------------------------------------------------

Title: Which Language Is Hardest for Siri? 8 Languages, Ranked by What Breaks Speech AI
Other title options:
- Why Voice Assistants Struggle With Finnish, Arabic and Polish
- The Hardest Languages for Speech Recognition (and Why)

Thumbnail text: "Hardest language for Siri?" with 3 small flag-free language labels:
FINNISH · ARABIC · POLISH. Don't use flags, because a language isn't a country, and this
audience will point that out.

Description:
Apple recently posted eight Siri Language Engineer jobs in Barcelona, one for each of eight
languages. We looked at what makes each one hard for speech recognition and text-to-speech:
British English, Dutch, Spanish, Arabic, Danish, Finnish, Norwegian and Polish.

Which would you call the hardest, and which language did we leave out? Tell us in the
comments.

New speech AI jobs with pay, including language engineering roles, one free email every Tuesday:
https://speechtechjobs.com/?utm_source=youtube&utm_medium=video&utm_campaign=yt-02-languages#newsletter

[chapters go here after editing]

Narration voice generated with ElevenLabs.

Tags: speech recognition, text to speech, Siri, linguistics, language engineer, computational
linguistics, Finnish, Arabic, Polish, Danish, voice assistant

---------------------------------------------------------------------------
PROMPT FOR CLAUDE DESIGN (paste as is)
---------------------------------------------------------------------------

Make a 12-slide video slideshow, landscape 1920×1080, in the same visual style as my
SpeechTechJobs LinkedIn carousels. Slides 3–10 share one layout: the language name large on
the left, and on the right a short headline, one line of text and the example in a
highlighted box. Text must be readable on a phone. Show "speechtechjobs.com" small in a
bottom corner of every slide. Also make a 1280×720 thumbnail: "Hardest language for
Siri?" very large, with "FINNISH · ARABIC · POLISH" smaller below it. Don't use flags. Use
the text below word for word.

SLIDE 1
Headline: 8 languages. 8 Siri jobs. One question:
Big: Which is hardest for a voice assistant?

SLIDE 2
Headline: Two jobs, two directions
Text: Speech recognition: voice → text
Text: Text-to-speech: text → voice
Small: A voice assistant needs both.

SLIDE 3
Language: British English
Headline: Not one accent. Dozens.
Example: Glasgow · Liverpool · Cardiff · London — and "colour", not "color"

SLIDE 4
Language: Dutch
Headline: Words that don't exist until you say them
Example: ziektekostenverzekering = health insurance

SLIDE 5
Language: Spanish
Headline: Which Spanish?
Example: vosotros (Spain) vs. ustedes (Latin America)

SLIDE 6
Language: Arabic
Headline: People speak one Arabic and write another
Example: Short vowels usually aren't written. Like English "b_t": bat? bet? bit? but?

SLIDE 7
Language: Danish
Headline: Spelling and sound drift far apart
Example: hun (she) vs. hund (dog), told apart by the "stød", a creaky catch in the voice

SLIDE 8
Language: Finnish
Headline: One word, hundreds of forms
Example: talossanikin = "in my house, too"
Example: tuli (fire) · tuuli (wind) · tulli (customs)

SLIDE 9
Language: Norwegian
Headline: Two ways to write it, no standard way to say it
Example: Bokmål and Nynorsk · bønder (farmers) vs. bønner (beans)

SLIDE 10
Language: Polish
Headline: Even numbers have grammar
Example: 2 koty = dwa koty (2 cats) · 2 kobiety = dwie kobiety (2 women)
Example: chrząszcz = beetle

SLIDE 11
Headline: Our guess
Text: Hardest to recognize: Finnish or Arabic
Text: Hardest to speak: Arabic or Polish
Big: What's yours?

SLIDE 12
Headline: Real jobs solve these problems.
Text: New speech AI roles every Tuesday, with pay. One free email.
Big: speechtechjobs.com

---------------------------------------------------------------------------
NARRATION (one ElevenLabs clip per slide)
---------------------------------------------------------------------------

[SLIDE 1]
Apple recently posted eight jobs in Barcelona. Same title, Siri Language Engineer. Eight
different languages. So we wanted to know: which of these is hardest for a voice assistant?
Let's go through all eight, and at the end, you tell us which one you'd pick.

[SLIDE 2]
First, two quick terms. Speech recognition turns your voice into text. Text-to-speech does
the reverse: it reads text out loud. A voice assistant needs both, and every language breaks
them in its own way.

[SLIDE 3]
Let's start with the one you'd expect to be easy: British English. The problem is that it
isn't one accent. It's dozens. Most English speech data leans American, but Siri has to
understand someone from Glasgow, Liverpool or Cardiff just as well as someone from London.
And when it writes down what you said, it has to spell colour with a U.

[SLIDE 4]
Dutch. Dutch writes compound words as a single word, and people coin new ones all the time.
The word on screen means health insurance, and it's one word. So a speech recognizer can't
just keep a list of every Dutch word. It has to build words it has never seen before. And
then there's Belgian Dutch, with its own accents and vocabulary.

[SLIDE 5]
Spanish. The first question is: which Spanish? There's Spain, and there are around twenty
countries across Latin America, with different accents, different words, and even different
grammar. In Spain, you'd say vosotros to a group of friends. In Latin America, it's ustedes.
The good news is that Spanish spelling follows sound closely, which makes text-to-speech
easier than it is in English.

[SLIDE 6]
Arabic. People speak one Arabic and write another. Everyday speech is Egyptian, Gulf,
Levantine or Maghrebi Arabic, and those can be very different from each other. Writing is
usually Modern Standard Arabic. And written Arabic usually leaves out the short vowels.
Here's a rough English comparison: if you only saw the letters B and T, is it bat, bet,
bit, or but? You'd work it out from context. Text-to-speech has to do the same thing,
before it can say a single word.

[SLIDE 7]
Danish. Here, spelling and sound drift far apart. Spoken Danish softens or drops many
consonants, and it has an unusually large set of vowel sounds. Swedes and Norwegians often
say they can read Danish more easily than they can understand it spoken. Look at the two
words on screen: she, and dog. They sound almost the same. What tells them apart is a
little creaky catch in the voice, called the stød. A speech recognizer has to hear it.

[SLIDE 8]
Finnish. Finnish stacks endings onto words. The single word on screen means "in my house,
too." House, in, my, and too, all in one word. So the list of possible words explodes.
And in Finnish, how long you hold a sound changes the meaning. The three words below it
differ only in the length of one sound, and they mean fire, wind, and customs. Get the
timing wrong, and you've said a different word.

[SLIDE 9]
Norwegian. There are two official ways to write it, Bokmål and Nynorsk. And there's no
standard way to say it. Norwegians speak their own dialect at work, on television, and to
Siri. On top of that, pitch can change meaning. The two words on screen, farmers and beans,
can sound identical apart from the melody of the word.

[SLIDE 10]
Polish. In Polish, even numbers have grammar. To read the digit two out loud,
text-to-speech has to know what comes after it. Two cats uses one word for two. Two women
uses a different one, because the word for woman is feminine. Add seven grammatical cases
and some famously dense clusters of consonants, like the word for beetle on screen, and
Polish is a real challenge in both directions.

[SLIDE 11]
So, which is hardest? Our guess is that it depends on the direction. For speech
recognition, Finnish and Arabic are strong candidates: too many word forms on one side, too
many spoken varieties on the other. For text-to-speech, Arabic and Polish, because the
system has to work out the vowels, or the grammar, before it can say anything. But we'd
rather hear from people who've built these systems. Which one would you pick? And which
language did we leave out?

[SLIDE 12]
These are real jobs. Apple, Amazon and dozens of startups hire language engineers,
linguists and speech scientists to solve exactly these problems. Every Tuesday, we send one
free email with new speech AI jobs and what they pay. The link is in the description.

---------------------------------------------------------------------------
PRONUNCIATION CHECKS
---------------------------------------------------------------------------

- Bokmål ≈ "BOOK-mawl", Nynorsk ≈ "NEE-norshk". If the voice gets either one wrong, respell
  it in the narration only. Leave the slide spelling as it is.
- stød ≈ "stuhth" (the "th" as in "this"). Respell it in the narration if needed.
- vosotros and ustedes are usually fine, but listen once.
- Maghrebi ≈ "MAHG-ruh-bee".
- Have someone check the Danish, Finnish, Norwegian and Polish examples on the slides
  before you publish. All of them come from the carousel.

---------------------------------------------------------------------------
SHORTS CUT (vertical, ~35 s; slide 10, then 11)
---------------------------------------------------------------------------

In Polish, a computer has to know grammar just to read the number two. Two cats and two
women use different words for two, because the word for woman is feminine. So before Polish
text-to-speech can say a number, it has to look ahead at the word that comes next. Apple is
hiring Siri language engineers for problems exactly like this. Which language do you think
is hardest for a voice assistant?
