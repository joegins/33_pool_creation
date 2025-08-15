#!/usr/bin/env python3
"""
33 Pool Schedule Generator for NFL Season

This script generates a schedule for a 33 Pool where 32 entrants are assigned
NFL teams each week, with each entrant getting exactly one bye week that
corresponds to their assigned team's bye week.

The script fetches NFL bye week data from ESPN's API and generates a valid
schedule that satisfies all pool constraints.
"""

import requests
import json
import os
import random
import csv
import time
import datetime
from typing import Dict, List, Set, Tuple, Optional

# Configuration constants
NFL_TEAMS = [
    "ARI", "ATL", "BAL", "BUF", "CAR", "CHI", "CIN", "CLE", "DAL", "DEN",
    "DET", "GB", "HOU", "IND", "JAX", "KC", "LV", "LAC", "LAR", "MIA",
    "MIN", "NE", "NO", "NYG", "NYJ", "PHI", "PIT", "SF", "SEA", "TB", "TEN", "WAS"
]

POOL_CONFIG = {
    "num_entrants": 32,
    "num_weeks": 18,
    "max_teams_per_entrant": 2,
    "max_retry_attempts": 10000,
    "min_unique_teams_per_entrant": 16
}

# Get current year
CURRENT_YEAR = datetime.datetime.now().year

CACHE_FILE = f"nfl_bye_weeks_{CURRENT_YEAR}.json"
ESPN_API_BASE_URL = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard"
API_REQUEST_DELAY = 0.5  # seconds between API calls




class ScheduleValidator:
    """Handles validation of generated schedules against pool rules."""
    
    def __init__(self, bye_weeks: Dict[str, int]):
        self.bye_weeks = bye_weeks
        self.num_entrants = POOL_CONFIG["num_entrants"]
        self.num_weeks = POOL_CONFIG["num_weeks"]
        self.max_teams_per_entrant = POOL_CONFIG["max_teams_per_entrant"]
    
    def validate_schedule(self, schedule: List[List[str]]) -> Tuple[bool, List[str]]:
        """
        Validate the generated schedule against all pool constraints.
        
        Args:
            schedule: 2D list where schedule[entrant][week] = team or "BYE"
            
        Returns:
            Tuple of (is_valid, list_of_violations)
        """
        violations = []
        
        # Check individual entrant constraints
        violations.extend(self._check_entrant_constraints(schedule))
        
        # Check bye week alignment
        violations.extend(self._check_bye_week_alignment(schedule))
        
        # Check weekly team usage
        violations.extend(self._check_weekly_team_usage(schedule))
        
        return len(violations) == 0, violations
    
    def _check_entrant_constraints(self, schedule: List[List[str]]) -> List[str]:
        """Check that each entrant follows individual constraints."""
        violations = []
        
        for entrant_idx in range(self.num_entrants):
            entrant_schedule = schedule[entrant_idx]
            
            # Count team assignments and bye weeks per entrant
            team_counts = {}
            bye_count = 0
            
            for week in range(self.num_weeks):
                team = entrant_schedule[week]
                if team == "BYE" or team == "":
                    bye_count += 1
                else:
                    team_counts[team] = team_counts.get(team, 0) + 1
            
            # Check bye week constraint (exactly one per entrant)
            if bye_count != 1:
                violations.append(
                    f"Entrant {entrant_idx + 1} has {bye_count} bye weeks (should be 1)"
                )
            
            # Check team assignment constraint (max 2 per team)
            for team, count in team_counts.items():
                if count > self.max_teams_per_entrant:
                    violations.append(
                        f"Entrant {entrant_idx + 1} assigned {team} {count} times "
                        f"(max {self.max_teams_per_entrant})"
                    )
            
            # Check minimum unique teams constraint
            if len(team_counts) < POOL_CONFIG["min_unique_teams_per_entrant"]:
                violations.append(
                    f"Entrant {entrant_idx + 1} has only {len(team_counts)} unique teams "
                    f"(minimum {POOL_CONFIG['min_unique_teams_per_entrant']} required)"
                )
        
        return violations
    
    def _check_bye_week_alignment(self, schedule: List[List[str]]) -> List[str]:
        """Check that bye weeks align with assigned teams' actual bye weeks."""
        violations = []
        
        for entrant_idx in range(self.num_entrants):
            entrant_schedule = schedule[entrant_idx]
            
            for week in range(self.num_weeks):
                if entrant_schedule[week] == "BYE" or entrant_schedule[week] == "":
                    # Find which team this entrant was assigned that should be on bye this week
                    assigned_teams = [
                        team for team in entrant_schedule 
                        if team != "BYE" and team != ""
                    ]
                    
                    bye_aligned = any(
                        self.bye_weeks.get(team) == week + 1  # week is 0-indexed, bye_weeks is 1-indexed
                        for team in assigned_teams
                    )
                    
                    if not bye_aligned:
                        violations.append(
                            f"Entrant {entrant_idx + 1} bye week {week + 1} doesn't align "
                            f"with any assigned team's bye"
                        )
        
        return violations
    
    def _check_weekly_team_usage(self, schedule: List[List[str]]) -> List[str]:
        """Check that each team is used exactly once per week (unless on bye)."""
        violations = []
        
        for week in range(self.num_weeks):
            teams_used_this_week = set()
            
            # Find teams on bye this week
            teams_on_bye_this_week = {
                team for team, bye_week in self.bye_weeks.items() 
                if bye_week == week + 1  # Convert to 0-indexed
            }
            
            # Check each entrant's assignment for this week
            for entrant_idx in range(self.num_entrants):
                team = schedule[entrant_idx][week]
                if team != "BYE" and team != "":
                    if team in teams_used_this_week:
                        violations.append(f"Week {week + 1}: Team {team} used multiple times")
                    teams_used_this_week.add(team)
            
            # Verify all non-bye teams are used exactly once
            expected_teams = set(NFL_TEAMS) - teams_on_bye_this_week
            if teams_used_this_week != expected_teams:
                missing = expected_teams - teams_used_this_week
                extra = teams_used_this_week - expected_teams
                
                if missing:
                    violations.append(f"Week {week + 1}: Missing teams: {', '.join(sorted(missing))}")
                if extra:
                    violations.append(f"Week {week + 1}: Extra teams: {', '.join(sorted(extra))}")
        
        return violations


class ByeWeekFetcher:
    """Handles fetching and caching of NFL bye week data."""
    
    def __init__(self, cache_file: str = CACHE_FILE):
        self.cache_file = cache_file
    
    def get_bye_weeks(self, year: int) -> Dict[str, int]:
        """
        Fetch NFL bye weeks for the given year from ESPN's API.
        Cache the data to avoid repeated API calls.
        
        Args:
            year: NFL season year
            
        Returns:
            Dictionary mapping team abbreviations to bye week numbers
        """
        # Try to load cached data first
        cached_data = self._load_cached_data(year)
        if cached_data:
            return cached_data
        
        # Fetch fresh data from API
        print(f"Fetching bye week data for {year} from ESPN API...")
        bye_weeks = self._fetch_from_api(year)
        
        # Cache the data
        self._save_to_cache(bye_weeks)
        
        return bye_weeks
    
    def _load_cached_data(self, year: int) -> Optional[Dict[str, int]]:
        """Load bye week data from cache file."""
        if not os.path.exists(self.cache_file):
            return None
        
        try:
            with open(self.cache_file, "r") as f:
                cached_data = json.load(f)
                print(f"Loaded cached bye week data for {year}")
                return cached_data
        except (json.JSONDecodeError, KeyError):
            print("Invalid cache file, fetching fresh data...")
            return None
    
    def _fetch_from_api(self, year: int) -> Dict[str, int]:
        """Fetch bye week data from ESPN API."""
        bye_weeks = {}
        weekly_teams = {week: set() for week in range(1, 19)}
        
        for week in range(1, 19):
            try:
                teams_in_week = self._get_teams_for_week(week, year)
                weekly_teams[week] = teams_in_week
                
                # Be respectful to the API
                time.sleep(API_REQUEST_DELAY)
                
            except Exception as e:
                print(f"Error fetching week {week}: {e}")
                continue
        
        # Determine bye weeks: teams missing from a week are on bye that week
        for week in range(1, 19):
            teams_this_week = weekly_teams[week]
            for team in NFL_TEAMS:
                if team not in teams_this_week:
                    bye_weeks[team] = week
        
        # Verify we have exactly 32 teams with bye weeks
        if len(bye_weeks) != len(NFL_TEAMS):
            print(f"Warning: Found {len(bye_weeks)} teams with bye weeks, expected {len(NFL_TEAMS)}")
        
        return bye_weeks
    
    def _get_teams_for_week(self, week: int, year: int) -> Set[str]:
        """Get all teams playing in a specific week."""
        url = f"{ESPN_API_BASE_URL}?week={week}&year={year}"
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        
        data = response.json()
        teams_in_week = set()
        
        # Extract teams from the events (games) in this week
        if 'events' in data:
            for event in data['events']:
                if 'competitions' in event:
                    for competition in event['competitions']:
                        if 'competitors' in competition:
                            for competitor in competition['competitors']:
                                if 'team' in competitor and 'abbreviation' in competitor['team']:
                                    team_abbr = competitor['team']['abbreviation']
                                    if team_abbr in NFL_TEAMS:
                                        teams_in_week.add(team_abbr)
        
        return teams_in_week
    
    def _save_to_cache(self, bye_weeks: Dict[str, int]) -> None:
        """Save bye week data to cache file."""
        try:
            with open(self.cache_file, "w") as f:
                json.dump(bye_weeks, f, indent=2)
            print(f"Bye week data cached to {self.cache_file}")
        except Exception as e:
            print(f"Warning: Could not cache bye week data: {e}")


class ScheduleGenerator:
    """Generates valid schedules for the 33 Pool."""
    
    def __init__(self, bye_weeks: Dict[str, int]):
        self.bye_weeks = bye_weeks
        self.num_entrants = POOL_CONFIG["num_entrants"]
        self.num_weeks = POOL_CONFIG["num_weeks"]
        self.max_teams_per_entrant = POOL_CONFIG["max_teams_per_entrant"]
        self.max_retries = POOL_CONFIG["max_retry_attempts"]
    
    def generate_schedule(self) -> List[List[str]]:
        """
        Generate a valid schedule using a week-by-week approach.
        
        Returns:
            2D list representing the schedule
            
        Raises:
            RuntimeError: If no valid schedule can be generated
        """
        print("Generating schedule week-by-week...")
        
        for attempt in range(self.max_retries):
            if attempt > 0 and attempt % 1000 == 0:
                print(f"  Retry attempt {attempt}...")
            
            try:
                schedule = self._attempt_schedule_generation()
                
                # Validate the complete schedule
                validator = ScheduleValidator(self.bye_weeks)
                is_valid, violations = validator.validate_schedule(schedule)
                
                if is_valid:
                    print(f"Valid schedule generated on attempt {attempt + 1}")
                    return schedule
                else:
                    self._log_validation_failures(attempt, violations)
                    
            except Exception as e:
                if attempt == self.max_retries - 1:
                    print(f"Final attempt failed with error: {e}")
                continue
        
        raise RuntimeError(f"Failed to generate valid schedule after {self.max_retries} attempts")
    
    def _attempt_schedule_generation(self) -> List[List[str]]:
        """Attempt to generate a single schedule."""
        # Initialize schedule and tracking structures
        schedule = [["" for _ in range(self.num_weeks)] for _ in range(self.num_entrants)]
        team_usage = [[0 for _ in range(len(NFL_TEAMS))] for _ in range(self.num_entrants)]
        week_teams_used = [set() for _ in range(self.num_weeks)]
        
        # Generate schedule week by week
        for week in range(self.num_weeks):
            self._assign_week_schedule(
                week, schedule, team_usage, week_teams_used
            )
        
        # Verify all entrants have exactly one bye week
        self._verify_bye_week_counts(schedule)
        
        return schedule
    
    def _assign_week_schedule(self, week: int, schedule: List[List[str]], 
                             team_usage: List[List[int]], week_teams_used: List[Set[str]]) -> None:
        """Assign teams and bye weeks for a specific week."""
        # Find teams on bye this week
        teams_on_bye = {
            team for team, bye_week in self.bye_weeks.items() 
            if bye_week == week + 1
        }
        available_teams = [team for team in NFL_TEAMS if team not in teams_on_bye]
        
        # Shuffle available teams for randomness
        random.shuffle(available_teams)
        
        # First, assign bye weeks to some entrants for this week
        self._assign_bye_weeks_for_week(week, schedule, teams_on_bye)
        
        # Now assign teams to remaining entrants for this week
        self._assign_teams_for_week(week, schedule, team_usage, week_teams_used, available_teams)
    
    def _assign_bye_weeks_for_week(self, week: int, schedule: List[List[str]], 
                                   teams_on_bye: Set[str]) -> None:
        """Assign bye weeks to entrants who have teams on bye this week."""
        bye_assignments_needed = len(teams_on_bye)
        bye_assignments_made = 0
        
        # Randomly select entrants to have bye weeks this week
        entrants_for_bye = list(range(self.num_entrants))
        random.shuffle(entrants_for_bye)
        
        for entrant_idx in entrants_for_bye:
            if bye_assignments_made >= bye_assignments_needed:
                break
            
            if self._can_assign_bye_week(entrant_idx, week, schedule):
                schedule[entrant_idx][week] = "BYE"
                bye_assignments_made += 1
    
    def _can_assign_bye_week(self, entrant_idx: int, week: int, 
                             schedule: List[List[str]]) -> bool:
        """Check if an entrant can be assigned a bye week."""
        # Check if this entrant hasn't had a bye week yet
        bye_count = sum(1 for w in range(self.num_weeks) if schedule[entrant_idx][w] == "BYE")
        if bye_count > 0:
            return False
        
        # Check if this entrant has a team assigned that has a bye this week
        for w in range(self.num_weeks):
            if schedule[entrant_idx][w] != "" and schedule[entrant_idx][w] != "BYE":
                if self.bye_weeks[schedule[entrant_idx][w]] == week + 1:
                    return True
        
        return False
    
    def _assign_teams_for_week(self, week: int, schedule: List[List[str]], 
                               team_usage: List[List[int]], week_teams_used: List[Set[str]], 
                               available_teams: List[str]) -> None:
        """Assign teams to entrants for a specific week."""
        for entrant_idx in range(self.num_entrants):
            # Skip if this entrant already has a bye week assigned
            if schedule[entrant_idx][week] == "BYE":
                continue
            
            # Find a team that can be assigned to this entrant
            team_assigned = self._assign_team_to_entrant(
                entrant_idx, week, schedule, team_usage, week_teams_used, available_teams
            )
            
            if not team_assigned:
                raise ValueError(
                    f"Could not assign team to entrant {entrant_idx + 1} in week {week + 1}"
                )
    
    def _assign_team_to_entrant(self, entrant_idx: int, week: int, 
                                schedule: List[List[str]], team_usage: List[List[int]], 
                                week_teams_used: List[Set[str]], 
                                available_teams: List[str]) -> bool:
        """Assign a team to a specific entrant for a specific week."""
        # Sort available teams to prefer unused teams first (helps meet minimum unique teams constraint)
        available_teams_sorted = sorted(
            available_teams,
            key=lambda team: team_usage[entrant_idx][NFL_TEAMS.index(team)]
        )
        
        for team in available_teams_sorted:
            # Check if this team can be assigned to this entrant
            if (team not in week_teams_used[week] and  # Team not used this week
                team_usage[entrant_idx][NFL_TEAMS.index(team)] < self.max_teams_per_entrant):  # Max per team
                
                # Make the assignment
                schedule[entrant_idx][week] = team
                team_usage[entrant_idx][NFL_TEAMS.index(team)] += 1
                week_teams_used[week].add(team)
                return True
        
        return False
    
    def _verify_bye_week_counts(self, schedule: List[List[str]]) -> None:
        """Verify all entrants have exactly one bye week."""
        for entrant_idx in range(self.num_entrants):
            bye_count = sum(1 for week in range(self.num_weeks) if schedule[entrant_idx][week] == "BYE")
            if bye_count != 1:
                raise ValueError(
                    f"Entrant {entrant_idx + 1} has {bye_count} bye weeks (should be 1)"
                )
    
    def _log_validation_failures(self, attempt: int, violations: List[str]) -> None:
        """Log validation failures for debugging."""
        print(f"Schedule validation failed on attempt {attempt + 1}:")
        for violation in violations[:3]:  # Show first 3 violations
            print(f"  {violation}")
        if len(violations) > 3:
            print(f"  ... and {len(violations) - 3} more violations")


class ScheduleDisplay:
    """Handles display and formatting of generated schedules."""
    
    def __init__(self, bye_weeks: Dict[str, int]):
        self.bye_weeks = bye_weeks
        self.num_entrants = POOL_CONFIG["num_entrants"]
        self.num_weeks = POOL_CONFIG["num_weeks"]
    
    def print_schedule(self, schedule: List[List[str]]) -> None:
        """Print the schedule in a formatted table."""
        print("\n" + "="*80)
        print("33 POOL SCHEDULE")
        print("="*80)
        
        self._print_schedule_header()
        self._print_schedule_body(schedule)
        self._print_bye_week_summary()
        self._print_entrant_statistics(schedule)
    
    def _print_schedule_header(self) -> None:
        """Print the schedule table header."""
        header = "Entrant".ljust(12)
        for week in range(1, self.num_weeks + 1):
            header += f"Week_{week}".ljust(8)
        print(header)
        print("-" * (12 + self.num_weeks * 8))
    
    def _print_schedule_body(self, schedule: List[List[str]]) -> None:
        """Print the main schedule table body."""
        for entrant_idx in range(self.num_entrants):
            row = f"Entrant_{entrant_idx + 1}".ljust(12)
            for week in range(self.num_weeks):
                cell = schedule[entrant_idx][week]
                if cell == "BYE" or cell == "":
                    row += "BYE    ".ljust(8)
                else:
                    row += f"{cell}     ".ljust(8)
            print(row)
        
        print("-" * (12 + self.num_weeks * 8))
    
    def _print_bye_week_summary(self) -> None:
        """Print a summary of bye weeks by week."""
        print("\nBYE WEEK SUMMARY:")
        bye_summary = {}
        for team, bye_week in self.bye_weeks.items():
            if bye_week not in bye_summary:
                bye_summary[bye_week] = []
            bye_summary[bye_week].append(team)
        
        for week in sorted(bye_summary.keys()):
            teams = bye_summary[week]
            print(f"Week {week}: {', '.join(sorted(teams))}")
    
    def _print_entrant_statistics(self, schedule: List[List[str]]) -> None:
        """Print statistics about team assignments for each entrant."""
        print("\nENTRANT STATISTICS:")
        print("-" * 50)
        
        # Calculate statistics for each entrant
        entrant_stats = []
        for entrant_idx in range(self.num_entrants):
            entrant_schedule = schedule[entrant_idx]
            
            # Count unique teams assigned (excluding BYE weeks)
            unique_teams = set()
            team_counts = {}
            
            for week in range(self.num_weeks):
                team = entrant_schedule[week]
                if team != "BYE" and team != "":
                    unique_teams.add(team)
                    team_counts[team] = team_counts.get(team, 0) + 1
            
            # Find teams used multiple times
            teams_used_multiple = [team for team, count in team_counts.items() if count > 1]
            
            entrant_stats.append({
                'entrant_num': entrant_idx + 1,
                'unique_teams': len(unique_teams),
                'teams_used_multiple': teams_used_multiple
            })
        
        # Print statistics in a formatted table
        print(f"{'Entrant':<10} {'Unique Teams':<15} {'Teams Used 2x':<20}")
        print("-" * 50)
        
        for stats in entrant_stats:
            multiple_teams_str = ", ".join(stats['teams_used_multiple']) if stats['teams_used_multiple'] else "None"
            print(f"{'Entrant_' + str(stats['entrant_num']):<10} {stats['unique_teams']:<15} {multiple_teams_str:<20}")
        
        # Print summary statistics
        print("-" * 50)
        unique_counts = [stats['unique_teams'] for stats in entrant_stats]
        avg_unique = sum(unique_counts) / len(unique_counts)
        min_unique = min(unique_counts)
        max_unique = max(unique_counts)
        
        print(f"Summary:")
        print(f"  Average unique teams per entrant: {avg_unique:.1f}")
        print(f"  Min unique teams: {min_unique}")
        print(f"  Max unique teams: {max_unique}")
        print(f"  Target minimum: {POOL_CONFIG['min_unique_teams_per_entrant']}")
        
        # Check if constraint is met
        if min_unique >= POOL_CONFIG['min_unique_teams_per_entrant']:
            print(f"  ✓ All entrants meet minimum unique teams requirement")
        else:
            print(f"  ✗ Some entrants below minimum unique teams requirement")


class ScheduleExporter:
    """Handles exporting schedules to CSV format."""
    
    def __init__(self):
        self.num_entrants = POOL_CONFIG["num_entrants"]
        self.num_weeks = POOL_CONFIG["num_weeks"]
    
    def save_schedule(self, schedule: List[List[str]], filename: str) -> None:
        """
        Save the schedule to a CSV file.
        
        Args:
            schedule: 2D list representing the schedule
            filename: Output CSV filename
        """
        with open(filename, 'w', newline='') as csvfile:
            writer = csv.writer(csvfile)
            
            # Write header
            header = ["Entrant"] + [f"Week_{week}" for week in range(1, self.num_weeks + 1)]
            writer.writerow(header)
            
            # Write data
            for entrant_idx in range(self.num_entrants):
                csv_row = [f"Entrant_{entrant_idx + 1}"]
                for week in range(self.num_weeks):
                    cell = schedule[entrant_idx][week]
                    # Convert empty strings to "BYE" for CSV output
                    csv_row.append("BYE" if cell == "" else cell)
                writer.writerow(csv_row)
        
        print(f"\nSchedule saved to {filename}")


def main():
    """Main function to run the 33 Pool schedule generator."""
    print("33 POOL SCHEDULE GENERATOR")
    print("=" * 40)
    print(f"Pool Constraints:")
    print(f"  - {POOL_CONFIG['num_entrants']} entrants, {POOL_CONFIG['num_weeks']} weeks")
    print(f"  - Max {POOL_CONFIG['max_teams_per_entrant']} assignments per team per entrant")
    print(f"  - Minimum {POOL_CONFIG['min_unique_teams_per_entrant']} unique teams per entrant")
    print("=" * 40)
    
    # Set random seed for reproducibility
    SEED = 2024
    random.seed(SEED)
    print(f"Random seed set to {SEED} for reproducibility")
    
    print(f"Current year: {CURRENT_YEAR}")
    
    try:
        # Fetch or load bye week data
        bye_week_fetcher = ByeWeekFetcher()
        bye_weeks = bye_week_fetcher.get_bye_weeks(CURRENT_YEAR)
        
        # Display bye week information
        print(f"\nBye weeks loaded for {len(bye_weeks)} teams:")
        for team, bye_week in sorted(bye_weeks.items()):
            print(f"  {team}: Week {bye_week}")
        
        # Generate schedule
        schedule_generator = ScheduleGenerator(bye_weeks)
        schedule = schedule_generator.generate_schedule()
        
        # Display schedule
        schedule_display = ScheduleDisplay(bye_weeks)
        schedule_display.print_schedule(schedule)
        
        # Final validation
        print("\nPerforming final validation...")
        validator = ScheduleValidator(bye_weeks)
        is_valid, violations = validator.validate_schedule(schedule)
        
        if is_valid:
            print("✓ Schedule validation passed!")
        else:
            print("✗ Schedule validation failed:")
            for violation in violations:
                print(f"  {violation}")
            return
        
        # Generate dynamic filename based on current year
        filename = f"{CURRENT_YEAR}_33_pool.csv"
        
        # Prompt for save
        while True:
            response = input(f"\nSave schedule to {filename}? (y/N): ").strip().lower()
            if response in ['y', 'yes']:
                exporter = ScheduleExporter()
                exporter.save_schedule(schedule, filename)
                break
            elif response in ['n', 'no', '']:
                print("Schedule not saved.")
                break
            else:
                print("Please enter 'y' or 'n'.")
                
    except KeyboardInterrupt:
        print("\nOperation cancelled by user.")
    except Exception as e:
        print(f"\nError: {e}")
        print("Please check your internet connection and try again.")


if __name__ == "__main__":
    main()
