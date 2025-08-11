# 33 Pool Schedule Generator

A Python script that generates a "33 Pool" schedule for an NFL season, where 32 entrants are assigned NFL teams each week with specific constraints. This is different from pools where each entrant is assigned a team at the beginning of the season.

## Overview

The 33 Pool is a fantasy football pool where:
- 32 entrants participate
- Each entrant is assigned exactly one NFL team per week (Weeks 1-18)
- Every entrant gets exactly one bye week that corresponds to their assigned team's bye week
- No entrant may be assigned the same NFL team more than twice in the season
- Assignments are as random as possible while satisfying constraints

## Requirements

- Python 3.7+
- Internet connection (for first run to fetch NFL schedule)
- Required packages (see requirements.txt)

## Installation

1. Clone or download this repository
2. Install required packages:
   ```bash
   pip install -r requirements.txt
   ```

## Usage

Run the script directly:
```bash
python generate_33_pool.py
```

The script will:
1. Fetch the current year's NFL schedule from NFL.com (or load from cache)
2. Determine each team's bye week
3. Generate a valid schedule satisfying all constraints
4. Display the schedule in a formatted table
5. Prompt to save as `2025_33_pool.csv`

## Validation

Use the included validator to check existing 33 pool schedules:

```bash
python validate_33_pool.py <csv_file>
```

The validator checks:
- **Weekly Constraints**: Each week has exactly 32 total assignments (teams + BYEs)
- **Entrant Constraints**: Each entrant has exactly 1 BYE week during the season
- **Team Constraints**: No team assigned more than 2 times to the same entrant
- **Format Compliance**: Proper CSV structure and valid NFL team abbreviations
- **Balance**: Each entrant has at least 16 unique teams (recommended minimum)

**Note**: BYE weeks can be distributed flexibly across weeks (0 or more per week) as long as the total assignments per week equals 32.

## Features

- **Dynamic NFL Schedule Fetching**: Automatically retrieves current season bye weeks
- **Caching**: Saves bye week data to `nfl_bye_weeks.json` for offline use
- **Constraint Validation**: Ensures all pool rules are satisfied
- **Reproducible Results**: Uses fixed random seed (2025) for consistent output
- **Retry Logic**: Automatically retries if initial schedule generation fails
- **CSV Export**: Saves schedule in spreadsheet-friendly format

## Output Format

The generated CSV file contains:
- Rows: Entrants (Entrant_1 through Entrant_32)
- Columns: Weeks (Week_1 through Week_18)
- Values: NFL team abbreviations or "BYE"

## Algorithm

The script uses a greedy algorithm with retries:
1. Assigns teams week by week
2. Ensures bye week alignment
3. Validates constraints after each attempt
4. Retries up to 1000 times if needed

## Files

- `generate_33_pool.py` - Main script for generating 33 pool schedules
- `validate_33_pool.py` - Validation script for checking existing schedules
- `requirements.txt` - Python dependencies
- `nfl_bye_weeks.json` - Cached bye week data (created after first run)
- `2025_33_pool.csv` - Generated schedule (created after user confirmation)

## Notes

- First run requires internet connection to fetch NFL schedule
- Subsequent runs use cached data for faster execution
- The script respects NFL.com by adding delays between requests
- All constraint checks are O(n) for performance
- Results are reproducible with the fixed random seed

## Error Handling

The script handles:
- Network errors during NFL.com fetching
- Invalid cached data
- Constraint violation during schedule generation
- User cancellation
- File I/O errors

## Validation Examples

### Valid Schedule
```bash
python validate_33_pool.py 2025_33_pool.csv
# Output: ✅ VALIDATION PASSED
```

### Invalid Schedule
```bash
python validate_33_pool.py invalid_schedule.csv
# Output: ❌ VALIDATION FAILED with specific error details
```

### Common Validation Errors
- **Format Issues**: Wrong number of columns/rows
- **Team Issues**: Invalid NFL team abbreviations
- **Constraint Violations**: Wrong BYE week counts, duplicate teams per week
- **Balance Issues**: Entrants with too few unique teams

## License

This script is provided as-is for educational and entertainment purposes.
