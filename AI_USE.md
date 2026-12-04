# AI Use

This file documents how we used AI (Claude, by Anthropic) in this repository, the Quarter 1 report, and the Quarter 2 proposal, as required by the course. It covers the work done in Owen McFadden's sessions with Claude between November 16 and December 3, 2026.

## Summary

**Our group's work.** The project idea, the research question, the CBB Analytics data pull, the original data pipeline scripts, the 11-role model (choice of roles, anchor players, film review, feature groups, eligibility rules and tuning), the literature review, and the final wording of every section of the report and proposal. Every number in the report comes from code run on our data, and we checked each result before using it.

**What Claude did.**

1. **Writing support.** For most report and proposal sections, Claude wrote a plain-text first draft from our repository, notes and results. We rewrote each draft in our own words, and Claude then suggested grammar, wording and technical corrections to our version and converted it to LaTeX. Claude also wrote the math notation for the model, the LaTeX tables and figure blocks, and suggested changes to the Introduction and Data Description so they matched our final model.
2. **Analysis code.** Claude wrote scripts that computed the role distribution numbers (Section 3.2), the season-to-season stability check (Section 3.3), and data feasibility checks for the proposal, and made the two figures in Section 3. We ran the scripts that needed our licensed data on our own machines.
3. **Repository work.** Claude merged the 11-role model from the `archetype-comparison` branch into `main`, made our data pipeline scripts safe to publish (no API key, no personal paths, no unused private steps), wrote `run.py` and the `README.md`, and updated `SETUP.md` and the requirements file.

## Process and prompts

Prompts are listed in order, grouped by task. Quotes are Owen's prompts, lightly shortened; bracketed text describes what Claude did in response.

### Understanding the model and results
- "can you connect to my github repo" and "can you look at the branch archetype-comparison" [cloned the repo and summarized the branch]
- "can you go through pooled_archetypes and summarize everything in there so I understand the process and results" [explained the notebook and fit script, and computed summary statistics from the results file]
- "how can I open the massive results CSV in a clean and interpretable format?" [made a cleaned, sorted copy of the results file for browsing]

### Quarter 2 proposal
- "we have to write a LaTeX format project proposal to start... just interpret and understand this" [summarized the requirements]
- "can you clean it up and give me a cleaned blank template" [made a blank LaTeX template from our Q1 report]
- "lets start with the problem statement (can you connect to my github repo to fully understand)" [drafted the problem statement and its math from the repo]
- "instead of writing in LaTeX can you write in plain text so I can manually rewrite them, and then send you my handwritten version to revise (simply suggest grammar and wording clarifications, as well as any technical mistakes) which you can then convert to LaTeX" [this became our process for every section]
- "you can make direct changes but please keep most of my wording consistent... only make the NECESSARY technical and grammatical changes" [revised and converted each of our rewritten sections]
- Introduction, Primary Output, Abstract and Data and Feasibility: same process, one section per prompt.
- "lets do the data feasability, walk me through what to do" [wrote `feasibility_schema.py` and `feasibility_checks.py`; Owen ran them on our data and shared the summary output]
- "lets do the schedule" and "can you make this a PDF" [drafted the 7-week schedule and made the PDF]

### Repository
- "can you help me commit the parts of the different branches that we want to use to main?" [asked which parts to keep, then opened a pull request adding `pooled_archetypes/` without the player-level results CSV]
- "is our repo now in shape" (with the course's README requirements) [listed what was missing: README, data access instructions, matching dependencies, a single run command]
- "yes I do... Can you make a version safe to include in the repo?" (for our API pull script), then the same for our table-building scripts [removed personal paths and request counts, unused private steps, and made the scripts write to a gitignored folder]
- "awesome, whats next?" [wrote `run.py`, `README.md` and the `SETUP.md` and requirements updates, committed under Owen's name]

### Quarter 1 report
- "lets go onto the report. Ill send you the requirements and what we have right now" [listed what no longer matched the 11-role model]
- Abstract, Gap and Contribution, Data Description, Table 1, Methods 2.1 to 2.4, Results 3.1 to 3.3, Discussion 4.1 to 4.4, Conclusion: for each, Claude drafted plain text, we rewrote it, and Claude revised and converted our version, as above.
- "lets do stability first, how should I do this?" [wrote `role_stability.py`; Owen ran it on our data]
- "okay lets make some figures" [made the two Results figures from the role results file]
- "Ill send over the whole LaTeX file and you can reccomend any changes" [reviewed the full report and listed suggested fixes]

## How the code was tested

- **`run.py`:** tested on a small stand-in notebook to confirm it runs a notebook from the right folder and saves the output; then run by Owen on our real data, producing the 16,723-row results file.
- **Data pipeline scripts:** run end to end on small fake tables with the same columns as the API data, to confirm each step reads the previous step's output. The original scripts had already been run on the real data.
- **`feasibility_checks.py`:** tested on fake data shaped like our tables; then run by Owen on our data. We used its counts in the proposal.
- **`role_stability.py`:** first run on a version of our results matched by player name; then run by Owen with real player IDs. The two runs agreed closely, and the report uses the player-ID version.
- **Numbers in the report:** every number in Results comes from these scripts or the model's results file. Owen checked the numbers in each section against the script output before finalizing.
- **Figures:** checked visually against Tables 4 and 5.
