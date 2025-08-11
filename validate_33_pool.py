#!/usr/bin/env python3
"""
33 Pool Schedule Validator

This script validates a 33 pool CSV schedule to ensure:
1. No column (week) contains duplicate teams
2. Each entrant row contains exactly 1 BYE
3. All teams are valid NFL teams
4. Schedule format is correct

Usage: python3 validate_33_pool.py <csv_file>
"""

import csv
import sys
import argparse
from typing import List, Dict, Set, Tuple
from pathlib import Path

# NFL teams (same as in generate_33_pool.py)
NFL_TEAMS = {
    'ARI', 'ATL', 'BAL', 'BUF', 'CAR', 'CHI', 'CIN', 'CLE',
    'DAL', 'DEN', 'DET', 'GB', 'HOU', 'IND', 'JAX', 'KC',
    'LV', 'LAC', 'LAR', 'MIA', 'MIN', 'NE', 'NO', 'NYG',
    'NYJ', 'PHI', 'PIT', 'SEA', 'SF', 'TB', 'TEN', 'WAS'
}

class ScheduleValidator:
    """Validates 33 pool CSV schedules."""
    
    def __init__(self):
        self.errors = []
        self.warnings = []
    
    def validate_csv(self, csv_file: str) -> bool:
        """Validate the CSV schedule file."""
        print(f"Validating: {csv_file}")
        print("=" * 50)
        
        try:
            schedule = self._load_csv(csv_file)
            if schedule is None:
                return False
            
            # Perform all validations
            self._validate_format(schedule)
            self._validate_teams(schedule)
            self._validate_weekly_uniqueness(schedule)
            self._validate_bye_weeks(schedule)
            self._validate_entrant_assignments(schedule)
            
            # Print results
            self._print_results()
            
            return len(self.errors) == 0
            
        except Exception as e:
            self.errors.append(f"Unexpected error: {str(e)}")
            self._print_results()
            return False
    
    def _load_csv(self, csv_file: str) -> List[List[str]]:
        """Load and parse the CSV file."""
        try:
            with open(csv_file, 'r', encoding='utf-8') as f:
                reader = csv.reader(f)
                rows = list(reader)
            
            if not rows:
                self.errors.append("CSV file is empty")
                return None
            
            # Remove header row and return data
            # Skip the first column (entrant names) and keep only the team assignments
            data_rows = []
            for row in rows[1:]:
                if len(row) > 1:  # Ensure row has data beyond just entrant name
                    data_rows.append(row[1:])  # Skip first column (entrant name)
            
            return data_rows
            
        except FileNotFoundError:
            self.errors.append(f"File not found: {csv_file}")
            return None
        except Exception as e:
            self.errors.append(f"Error reading CSV: {str(e)}")
            return None
    
    def _validate_format(self, schedule: List[List[str]]) -> None:
        """Validate basic format requirements."""
        if not schedule:
            self.errors.append("Schedule is empty")
            return
        
        num_entrants = len(schedule)
        if num_entrants != 32:
            self.errors.append(f"Expected 32 entrants, found {num_entrants}")
        
        # Check each row has the right number of columns
        expected_weeks = 18
        for i, row in enumerate(schedule):
            if len(row) != expected_weeks:
                self.errors.append(f"Row {i+1} has {len(row)} columns, expected {expected_weeks}")
                return  # Stop validation if format is wrong
    
    def _validate_teams(self, schedule: List[List[str]]) -> None:
        """Validate that all teams are valid NFL teams."""
        invalid_teams = set()
        
        for row_idx, row in enumerate(schedule):
            for col_idx, cell in enumerate(row):
                cell = cell.strip().upper()
                if cell and cell != "BYE" and cell not in NFL_TEAMS:
                    invalid_teams.add(cell)
                    self.errors.append(
                        f"Invalid team '{cell}' at row {row_idx+1}, column {col_idx+1}"
                    )
        
        if invalid_teams:
            self.warnings.append(f"Found {len(invalid_teams)} invalid teams: {', '.join(sorted(invalid_teams))}")
    
    def _validate_weekly_uniqueness(self, schedule: List[List[str]]) -> None:
        """Validate that no week (column) contains duplicate teams."""
        num_weeks = len(schedule[0]) if schedule else 0
        
        for week in range(num_weeks):
            teams_this_week = []
            bye_count = 0
            
            for row_idx, row in enumerate(schedule):
                if week < len(row):
                    cell = row[week].strip().upper()
                    if cell == "BYE":
                        bye_count += 1
                    elif cell:
                        teams_this_week.append((cell, row_idx + 1))
            
            # Check for duplicates
            seen_teams = set()
            duplicates = []
            
            for team, row_num in teams_this_week:
                if team in seen_teams:
                    duplicates.append(team)
                seen_teams.add(team)
            
            if duplicates:
                self.errors.append(
                    f"Week {week+1}: Duplicate teams found: {', '.join(sorted(set(duplicates)))}"
                )
            
            # Check that total assignments (teams + BYEs) equals 32
            total_assignments = len(seen_teams) + bye_count
            if total_assignments != 32:
                self.errors.append(
                    f"Week {week+1}: Total assignments = {total_assignments} "
                    f"({len(seen_teams)} teams + {bye_count} BYEs), expected 32"
                )
            
            # BYE weeks can be 0 or more as long as total = 32
            # No validation needed here since we already check total = 32
    
    def _validate_bye_weeks(self, schedule: List[List[str]]) -> None:
        """Validate that each entrant has exactly 1 BYE week."""
        for row_idx, row in enumerate(schedule):
            bye_count = sum(1 for cell in row if cell.strip().upper() == "BYE")
            
            if bye_count != 1:
                self.errors.append(
                    f"Entrant {row_idx+1}: Found {bye_count} BYE weeks, expected exactly 1"
                )
    
    def _validate_entrant_assignments(self, schedule: List[List[str]]) -> None:
        """Validate team assignment constraints for each entrant."""
        for row_idx, row in enumerate(schedule):
            team_counts = {}
            
            for cell in row:
                cell = cell.strip().upper()
                if cell and cell != "BYE":
                    team_counts[cell] = team_counts.get(cell, 0) + 1
            
            # Check max 2 assignments per team
            for team, count in team_counts.items():
                if count > 2:
                    self.errors.append(
                        f"Entrant {row_idx+1}: Team {team} assigned {count} times (max 2)"
                    )
            
            # Check minimum unique teams (should be at least 16)
            unique_teams = len(team_counts)
            if unique_teams < 16:
                self.warnings.append(
                    f"Entrant {row_idx+1}: Only {unique_teams} unique teams (recommended minimum: 16)"
                )
    
    def _print_results(self) -> None:
        """Print validation results."""
        if self.errors:
            print("❌ VALIDATION FAILED")
            print("\nErrors:")
            for error in self.errors:
                print(f"  • {error}")
        else:
            print("✅ VALIDATION PASSED")
        
        if self.warnings:
            print("\nWarnings:")
            for warning in self.warnings:
                print(f"  ⚠️  {warning}")
        
        print(f"\nSummary:")
        print(f"  Errors: {len(self.errors)}")
        print(f"  Warnings: {len(self.warnings)}")
        
        if not self.errors:
            print("  Schedule is valid and ready to use!")
        else:
            print(f"\nThis schedule violates 33 Pool rules:")
            print(f"  • Each week should have total assignments = 32 (teams + BYEs)")
            print(f"  • Each entrant should have exactly 1 BYE week")
            print(f"  • No team should be assigned more than 2 times to the same entrant")
            print(f"  • Each entrant should have at least 16 unique teams")


def main():
    """Main function."""
    parser = argparse.ArgumentParser(
        description="Validate a 33 pool CSV schedule",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python3 validate_33_pool.py 2025_33_pool.csv
  python3 validate_33_pool.py my_schedule.csv
        """
    )
    
    parser.add_argument(
        "csv_file",
        help="Path to the CSV file to validate"
    )
    
    args = parser.parse_args()
    
    # Check if file exists
    if not Path(args.csv_file).exists():
        print(f"Error: File '{args.csv_file}' not found")
        sys.exit(1)
    
    # Validate the schedule
    validator = ScheduleValidator()
    success = validator.validate_csv(args.csv_file)
    
    # Exit with appropriate code
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
