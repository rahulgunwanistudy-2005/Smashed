# Design

## The idea

The page is the road. You look straight down at the street where it happened, the way an officer draws it: two vehicles, tyre marks, measured distances. Everything we say is painted on the road or written on the officer's white sheet.

Lane markings already have a grammar that every driver knows. We use it:

- **A broken line** means open. Ruth really saw this.
- **A solid line** means a boundary was crossed. You put this there.

**The signature element** is that solid yellow line. In the reveal it is painted from the false word, across the page, to the question that planted it. Nothing else on the site is allowed to compete with it.

## Colour

| Name | Hex | Use |
|---|---|---|
| Asphalt | `#3D4C57` | The road |
| Wet road | `#2B3740` | Text on white, tyre marks |
| Road paint | `#F3F6F5` | The sheet, text on asphalt |
| Kerb | `#C3CCCF` | Pavement, quiet surfaces |
| Lane yellow | `#FFC629` | The line, and the main button. Only on asphalt |
| Brake light | `#C8102E` | False details only, as a solid patch or on white |

Every text pairing passes WCAG AA. Brake light on asphalt is 1.5 to 1, so it is never used. A false detail is also marked by a solid underline, never by colour alone.

## Type

**Overpass**, one family. It is an open typeface drawn from the lettering on American road signs.

- The phone number is set as road paint: very heavy, stretched tall and foreshortened, the way SLOW is painted to be read from a moving car.
- Ruth's words are the largest text on the live and reveal pages. Ours are small.
- Scale: 16, 20, 28, 44, 72. Body lines stay under 70 characters. Sentence case everywhere.

## Pages

Left-aligned throughout. The road runs top to bottom, so scrolling is driving.

**Case page.** The phone number is the hero.

```
| kerb |            asphalt             | kerb |
|      |   [parked car]                 |      |
|      |          \\ tyre marks         |      |
|      |      1 4 1 5                   |      |
|      |      5 5 5       painted,      |      |
|      |      0 1 4 2     foreshortened |      |
|      |                                |      |
|      |  A van hit a parked car last   |      |
|      |  night and drove off.          |      |
|      |  Ruth saw it. Call her.        |      |
|      |  [ Call from this page ]       |      |
```

**Live page.** The sheet, with Ruth's statement writing itself. The caller's questions are small, in the margin beside each answer. No marks, no colour, no hint.

```
|  Ruth's statement                                       |
|                       I was closing the shutters.       |
|                       I heard a bang.                   |
|  What did you see?    It was just the one bang.         |
```

**The reveal.** The sheet gives way to the road. Yellow cannot be seen on white, so the line needs the asphalt, and the change of ground marks the moment. Two lanes. What she first said, and what she says now.

```
|  First                 :  Now                    |
|  I heard a bang.       :  There was [glass]      |
|                        :  everywhere.    |       |
|                        :                 |       |
|  ========================================+       |
|  |                                               |
|  "How fast was it going when it smashed?"  Play  |
|  2 minutes 14 seconds in                         |
```

**How it works.** Plain text on the sheet: the study, what we exaggerated, how to ask better.

On a phone the two lanes stack, and the line runs down the right edge.

## Motion

One moment: the line paints itself from word to question, about 1.2 seconds, once. With reduced motion it is simply there. On the live page, words appear as they are spoken, because they are. Nothing else moves unless someone touches it.

## Words

Plain and factual, like a report. The site never winks. Before the call it says nothing about memory. After the call it does not scold.

## Checked against the usual AI look

| First idea | Problem | Now |
|---|---|---|
| Dark asphalt everywhere, yellow accents | Close to near-black with one neon | Mid-grey road, large white sheet, yellow for two things only |
| Small all-caps labels, like form fields | A template habit | Sentence case, and labels only where the page needs them |
| Typewriter face for statements | The standard detective look | Road-sign lettering |
| Numbered evidence markers | Decoration, not a sequence | Removed. Real times are used instead |
| Red on asphalt | Fails contrast | Red only on white, or as a solid patch |

## Before any page is called finished

Three rounds of screenshots at 390 and 1440 wide, keyboard only, reduced motion, and the empty, loading and failed states. The case page goes to the owner first, before the others are built.
