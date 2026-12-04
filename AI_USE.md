# AI Use

## Summary

**Our group's work.** The project idea, the research question, the CBB Analytics data pull, the original data pipeline scripts, the 11-role model (choice of roles, anchor players, film review, feature groups, eligibility rules and tuning), the literature review, and the final wording of every section of the report and proposal. Every number in the report comes from code run on our data, and we checked each result before using it.

**What Claude did.**

1. **Writing support.** For most report and proposal sections, Claude wrote a plain-text first draft from our repository, notes and results. We rewrote each draft in our own words, and Claude then suggested grammar, wording and technical corrections to our version and converted it to LaTeX. Claude also wrote the math notation for the model, the LaTeX tables and figure blocks, and suggested changes to the Introduction and Data Description so they matched our final model.
2. **Analysis code.** Claude wrote scripts that computed the role distribution numbers (Section 3.2), the season-to-season stability check (Section 3.3), and data feasibility checks for the proposal, and made the two figures in Section 3. We ran the scripts that needed our licensed data on our own machines.
3. **Repository work.** Claude merged the 11-role model from the `archetype-comparison` branch into `main`, made our data pipeline scripts safe to publish (no API key, no personal paths, no unused private steps), wrote `run.py` and the `README.md`, and updated `SETUP.md` and the requirements file.

## How the code was tested

- **`run.py`:** tested on a small stand-in notebook to confirm it runs a notebook from the right folder and saves the output; then run by Owen on our real data, producing the 16,723-row results file.
- **Data pipeline scripts:** run end to end on small fake tables with the same columns as the API data, to confirm each step reads the previous step's output. The original scripts had already been run on the real data.
- **`feasibility_checks.py`:** tested on fake data shaped like our tables; then run by Owen on our data. We used its counts in the proposal.
- **`role_stability.py`:** first run on a version of our results matched by player name; then run by Owen with real player IDs. The two runs agreed closely, and the report uses the player-ID version.
- **Numbers in the report:** every number in Results comes from these scripts or the model's results file. Owen checked the numbers in each section against the script output before finalizing.
- **Figures:** checked visually against Tables 4 and 5.
