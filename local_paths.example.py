# local_paths.example.py
# Template for your personal data location. This file IS committed to GitHub.
#
# Setup:
#   1. Copy this file and rename the copy to local_paths.py (same folder, repo root).
#   2. Change DATA_DIR below to your data folder (the folder that contains
#      README.md and data_dictionary.csv): either the shared "CBB Analytics Data"
#      folder from Google Drive, or data/cbb_api/upload if you rebuilt it with
#      data_pipeline/ (see README.md).
#   3. Run: python paths.py   (it lists every data file as OK or MISSING)
#
# local_paths.py is gitignored, so your personal path never goes to GitHub.

# Windows example:
DATA_DIR = r"C:\Users\yourname\Documents\CBB Analytics Data"

# Mac example (delete the Windows line above and use this instead):
# DATA_DIR = r"/Users/yourname/Documents/CBB Analytics Data"
