# 2. Ruth can only say words she has a reason to know

Status: accepted, 31 December 2026. To be confirmed by the stage 1 test.

## Context

The game's claim is that every false detail came from the caller. A model asked nicely to stay within the facts will still invent one sometimes. A second model checking the first can miss it too.

## Decision

Code checks each sentence before it is spoken. Every meaningful word must come from one of three places:

1. a fact Ruth saw, as written in the case file
2. a planted detail, in the caller's own words or from the authored list of what a loaded word implies ("smashed" implies broken glass)
3. a fixed list of everyday words that carry no evidence

A sentence that fails is regenerated once, then replaced by a written line for that belief.

## Cost

Some harmless sentences will be rejected. Stage 1 measures how many. If written lines appear in more than 1 turn in 10, we widen the everyday list or change the approach.
