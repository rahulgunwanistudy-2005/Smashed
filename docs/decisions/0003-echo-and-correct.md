# 3. Ruth repeats a loaded word, so a caller can take it back

Status: accepted, 31 December 2026. Replaces the "second mention" rule in the first plan.

## Context

Speech recognition can turn "passed" into "smashed". The reveal would then accuse the caller of a word they never said. We first planned to ignore a doubtful word until it was said twice. But Conversation Relay does not tell us how sure it is of a word, and the game is at its best when one word is enough.

## Decision

When a loaded word works on her, Ruth says it back: "Smashed... yes." If the caller answers "No, I said passed", that question's effect is undone and she apologises.

## Cost

A caller who does not notice is still blamed. On real calls we compare every blamed sentence with its recording and report how often it was wrong.
