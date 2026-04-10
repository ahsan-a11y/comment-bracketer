# Comment Letter Bracketer

Build a tool that extracts individual comments from CEQA public comment letter PDFs and produces structured output.

## Background

When a CEQA project goes out for public review, agencies and members of the public submit comment letters. The lead agency has to extract individual comments from each letter, assign them stable IDs (so they can be referenced later), and respond to each one in the Final EIR.

Doing this by hand is tedious and error-prone. Comment letters are messy PDFs with nested points, weird numbering schemes, and sometimes no numbering at all. You'll need to do a bit of research into how these letters should be broken down into individual issues.

There's no objectively correct way to split a comment letter. Two experienced reviewers will often bracket the same letter differently — one might treat a paragraph as a single comment while another splits it into three. Historical Final EIRs show how agencies have done it in the past, and that's useful context, but don't try to replicate their exact splits. Focus on producing a reasonable, consistent breakdown that captures each distinct issue raised.

## The work

Build a tool that takes a comment letter PDF and extracts the individual comments into structured output, something like:

```json
[
  {
    "comment_id": "2",
    "agency": "California Department of Fish and Wildlife",
    "commenter": "Caitlyn Oswalt",
    "title": "Environmental Scientist",
    "comment": "Issue: Work in the flowing portion of the Hangtown Creek could cause turbidity, siltation, or pollution downstream. Flows downstream should be provided during all times that the natural flow would have supported aquatic life. Said flows should be sufficient quality and quantity, and of appropriate temperature to support fish and other aquatic life both above and below the diversion.\nRecommendation: CDFW recommends if work in the flowing portion of the creek is unavoidable, the entire creek flow should be diverted around or through the work area during the excavation and/or construction operations. Creek flow should be diverted using gravity flow through temporary culverts/pipes/k-rails or pumped around the work site with the use of hoses. When a temporary dam or other artificial obstruction is being constructed, maintained, or placed in operation, sufficient water should at all times be allowed to pass downstream to maintain aquatic life below the dam pursuant to Section 5937 of the Fish and Game Code. Any temporary dam or other artificial obstruction constructed should only be built from clean materials such as, gravel bags, water dams, or clean/washed gravel which will cause little or no siltation. The City should divert flow in a manner that prevents turbidity, siltation, or pollution and provides flow downstream.",
    "comment_summary": "CDFW states that in-creek work could degrade Hangtown Creek through turbidity, siltation, or pollution and requests full flow diversion around or through the work area, maintenance of sufficient downstream flows for aquatic life under Fish and Game Code section 5937, and use of clean temporary dam materials.",
    "sch_number": "2024110681"
  }
]
```

Show your work on a few different letters with different formats.

## Sample files

Sample comment letters from real CEQA projects are included in the `samples/` directory. These are real PDFs from public review periods, pulled from CEQAnet. They vary in format — some are well-structured agency letters with numbered comments, others are less formal public letters with no numbering at all.

## Done when

- Your tool produces structured output for at least three real comment letters.
- Your README (update this one) explains how you handled the messy cases (nested comments, missing numbering, etc.) and where it still fails.

## Getting started

1. Use an AI API of your choice (OpenAI, Anthropic, Google, etc.) with your own API key. We'll refund you for API costs.
2. Look through the sample letters to get a feel for the variety of formats you'll encounter.
3. Do a bit of background reading on how CEQA comment letters work and how lead agencies typically bracket them into individual issues. Final EIRs on CEQAnet show how agencies did it historically — the responses-to-comments appendix numbers each comment and responds to it.
4. Build your tool, test it against the samples, and iterate.

## What to send back

When you're done, please update this README with:

- How to run the tool
- Your approach to extracting and numbering comments
- How you handled edge cases (nested comments, no numbering, multi-topic paragraphs, etc.)
- What surprised you
- What you'd do with more time
- How you'd evaluate whether this actually works in practice

Also include:

- A rough total of the hours you spent, so we can compensate you for your time.
- Any questions you'd want to ask us before shipping something like this for real.
