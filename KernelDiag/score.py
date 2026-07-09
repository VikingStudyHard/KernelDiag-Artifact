

#!/usr/bin/env python3
"""
Bug Analysis Tool - Compare ground truth with predictions
"""

import json
import csv
import os
import sys
from pathlib import Path
from typing import Dict, Optional, Tuple
import shutil


class BugAnalyzer:
    def __init__(self, json_file: str, csv_file: str = "bug_reviews.csv"):
        self.json_file = Path(json_file)
        self.csv_file = Path(csv_file)
        self.data = self.load_json()
        self.reviews = self.load_reviews()
        self.terminal_width = shutil.get_terminal_size().columns
        
    def load_json(self) -> Dict:
        """Load the JSON data file."""
        try:
            with open(self.json_file, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            print(f"Error: JSON file '{self.json_file}' not found.")
            sys.exit(1)
        except json.JSONDecodeError as e:
            print(f"Error: Invalid JSON format - {e}")
            sys.exit(1)
    
    def load_reviews(self) -> Dict[str, Dict[str, int]]:
        """Load existing reviews from CSV file."""
        reviews = {}
        if not self.csv_file.exists():
            return reviews
        
        try:
            with open(self.csv_file, 'r', newline='') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    bug_id = row['bug_id']
                    reviews[bug_id] = {
                        'consistency': int(row['consistency']),
                        'usefullness': int(row['usefullness']),
                        'readability': int(row['readability']),
                        'clarification': int(row['clarification'])
                    }
        except Exception as e:
            print(f"Warning: Could not load CSV file - {e}")
        
        return reviews
    
    def save_review(self, bug_id: str, scores: Tuple[int, int, int, int]):
        """Save review scores to CSV file."""
        file_exists = self.csv_file.exists()
        
        with open(self.csv_file, 'a', newline='') as f:
            writer = csv.writer(f)
            if not file_exists:
                writer.writerow(['bug_id', 'consistency', 'usefullness', 'readability', 'clarification'])
            writer.writerow([bug_id, scores[0], scores[1], scores[2], scores[3]])
        
        self.reviews[bug_id] = {
            'consistency': scores[0],
            'usefullness': scores[1],
            'readability': scores[2],
            'clarification': scores[3]
        }
    
    def is_complete(self, bug_id: str) -> bool:
        """Check if bug already has complete review."""
        return bug_id in self.reviews
    
    def clear_screen(self):
        """Clear terminal screen."""
        os.system('clear' if os.name == 'posix' else 'cls')
    
    def print_header(self, bug_id: str):
        """Print the header with bug ID."""
        print("=" * self.terminal_width)
        print(f"BUG ID: {bug_id}")
        print("=" * self.terminal_width)
        print()
    
    def print_wrapped(self, text: str, indent: int = 0, width: int = None):
        """Print text with word wrapping."""
        if width is None:
            width = self.terminal_width - indent
        
        lines = []
        for paragraph in text.split('\n'):
            if not paragraph.strip():
                print()
                continue
            
            # Word wrap
            words = paragraph.split()
            current_line = []
            current_length = 0
            
            for word in words:
                if current_length + len(word) + 1 <= width:
                    current_line.append(word)
                    current_length += len(word) + 1
                else:
                    if current_line:
                        print(' ' * indent + ' '.join(current_line))
                    current_line = [word]
                    current_length = len(word)
            
            if current_line:
                print(' ' * indent + ' '.join(current_line))
    
    def display_bug(self, bug_id: str, bug_data: Dict):
        """Display all bug information."""
        self.clear_screen()
        self.print_header(bug_id)
        
        # Line 2: PATCH_GROUND_TRUTH
        patch_gt = bug_data.get('PATCH_GROUND_TRUTH', 'N/A')
        print(f"[Buggy_method] {patch_gt}")
        print()
    
        # Line 3: MY_LOCATION
        my_location = bug_data.get('MY_LOCATION', 'N/A')
        print(f"[   my_method] {my_location}")
        print()


        
        # Two-column: RC_GROUND_TRUTH vs RC_PREDICTION
        rc_gt = bug_data.get('RC_GROUND_TRUTH', 'N/A')
        rc_pred = bug_data.get('RC_PREDICTION', 'N/A')

        
        self.display_two_column_with_paging(
            "Patch comment:",
            rc_gt,
            "My root cause:",
            rc_pred
        )
        
        # PATCH_DIFF
        patch_diff = bug_data.get('PATCH_DIFF', 'N/A')
        print("\n3. PATCH DIFF:")
        print("=" * self.terminal_width)
        self.print_wrapped(patch_diff, indent=0)
        print()

        # Line 4: MY_RANK
        my_rank = bug_data.get('MY_RANK', 'N/A')
        print(f"[my_rank] {my_rank}")
        print()
    
    def display_two_column_with_paging(self, left_title: str, left_content: str,
                                        right_title: str, right_content: str):
        """Display two columns with paging for long content."""
        print("\n" + "=" * self.terminal_width)
        print(f"{left_title:<{self.terminal_width//2}} {right_title}")
        print("=" * self.terminal_width)
        
        # Split into lines
        left_lines = left_content.split('\n')
        right_lines = right_content.split('\n')
        
        # Flatten paragraphs and wrap
        left_wrapped = []
        for para in left_lines:
            if para.strip():
                left_wrapped.extend(self.wrap_text(para, self.terminal_width//2 - 5))
            else:
                left_wrapped.append('')
        
        right_wrapped = []
        for para in right_lines:
            if para.strip():
                right_wrapped.extend(self.wrap_text(para, self.terminal_width//2 - 5))
            else:
                right_wrapped.append('')
        
        # Pad to same height
        max_lines = max(len(left_wrapped), len(right_wrapped))
        left_wrapped += [''] * (max_lines - len(left_wrapped))
        right_wrapped += [''] * (max_lines - len(right_wrapped))
        
        # Display with paging if too long
        page_size = 30
        total_pages = (max_lines + page_size - 1) // page_size
        
        for page in range(total_pages):
            start = page * page_size
            end = min(start + page_size, max_lines)
            
            print(f"\n--- Page {page+1}/{total_pages} ---")
            print("-" * self.terminal_width)
            
            for i in range(start, end):
                left = left_wrapped[i][:self.terminal_width//2 - 5]
                right = right_wrapped[i][:self.terminal_width//2 - 5]
                print(f"{left:<{self.terminal_width//2}} {right}")
            
            if page < total_pages - 1:
                input("\nPress Enter to continue...")
    
    def wrap_text(self, text: str, width: int) -> list:
        """Wrap text to specified width."""
        lines = []
        words = text.split()
        current_line = []
        current_length = 0
        
        for word in words:
            if current_length + len(word) + 1 <= width:
                current_line.append(word)
                current_length += len(word) + 1
            else:
                if current_line:
                    lines.append(' '.join(current_line))
                current_line = [word]
                current_length = len(word)
        
        if current_line:
            lines.append(' '.join(current_line))
        
        return lines if lines else ['']
    
    def get_score(self, metric_name: str, description: str) -> int:
        """Get integer score from user (0-5). Must provide valid input."""
        while True:
            try:
                print(f"\n> {metric_name}: {description}")
                value = input(f"Score (0-5): ").strip()
                score = int(value)
                if 0 <= score <= 5:
                    return score
                else:
                    print("Error: Please enter a number between 0 and 5.")
            except ValueError:
                print("Error: Invalid input. Please enter a number between 0 and 5.")
            except KeyboardInterrupt:
                print("\n\nInterrupted. Exiting...")
                sys.exit(0)
    
    def review_bug(self, bug_id: str) -> Optional[Tuple[int, int, int]]:
        """Get review scores for a bug."""
        print("\n" + "=" * self.terminal_width)
        print("REVIEW SCORES")
        print("=" * self.terminal_width)
        print("(1 for poor, 2 for marginal, 3 for acceptable, 4 for good, and 5 for excellent)")
        
        consistency = self.get_score(
            "Consistency",
            "How consistent is the prediction root cause with the logic in the patch comment?"
        )
        usefullness = self.get_score(
            "Usefullness",
            "How useful is the root cause for the kernel developers?"
        )
        readability = self.get_score(
            "Readability",
            "How clear and well-structured is my root cause?"
        )
        clarification = self.get_score(
            "Clarification",
            "How well does it clarify the root cause? (unambiguous? clear root cause propagation, not just symptom)"
        )
        
        # # If any score is missing, return None (skip)
        # if consistency is None or readability is None or clarification is None:
        #     print("\n⚠ Skipping this bug...")
        #     return None
        
        return (consistency, usefullness, readability, clarification)
    
    def run(self):
        """Main execution loop."""
        bugs = list(self.data.items())
        total = len(bugs)
        reviewed = 0
        skipped = 0
        
        print(f"Found {total} bugs in JSON file.")
        print(f"CSV file: {self.csv_file}")
        print(f"Terminal width: {self.terminal_width} columns")
        print()
        
        for i, (bug_id, bug_data) in enumerate(bugs, 1):
            # Check if already reviewed
            if self.is_complete(bug_id):
                print(f"[{i}/{total}] Skipping {bug_id} (already reviewed)")
                skipped += 1
                continue
            
            # Display bug
            self.display_bug(bug_id, bug_data)
            
            # # Get review
            # print(f"\n[{i}/{total}] Processing bug: {bug_id}")
            # scores = self.review_bug(bug_id)
            
            # if scores:
            #     self.save_review(bug_id, scores)
            #     reviewed += 1
            #     print(f"\n✓ Saved scores: consistency={scores[0]}, "
            #           f"readability={scores[1]}, clarification={scores[2]}")
            # else:
            #     print("\n→ Skipped this bug")
            # Get review
            print(f"\n[{i}/{total}] Processing bug: {bug_id}")
            scores = self.review_bug(bug_id)
            self.save_review(bug_id, scores)
            reviewed += 1
            print(f"\n✓ Saved scores: consistency={scores[0]}, " 
                f"usefullness={scores[1]}, "
                f"readability={scores[2]}, clarification={scores[3]}")
            
            # Prompt for next
            if i < total:
                input("\nPress Enter to continue to next bug...")
        
        # Summary
        print("\n" + "=" * self.terminal_width)
        print("COMPLETED")
        print("=" * self.terminal_width)
        print(f"Total bugs: {total}")
        print(f"Newly reviewed: {reviewed}")
        print(f"Previously reviewed: {skipped}")
        print(f"Results saved to: {self.csv_file}")
        

    


def main():
    import argparse
    
    parser = argparse.ArgumentParser(
        description='Analyze bug data and rate predictions'
    )
    parser.add_argument(
        'json_file',
        help='Path to the JSON file containing bug data'
    )
    parser.add_argument(
        '-o', '--output',
        default='bug_reviews.csv',
        help='Output CSV file (default: bug_reviews.csv)'
    )
    
    args = parser.parse_args()
    
    analyzer = BugAnalyzer(args.json_file, args.output)
    analyzer.run()


if __name__ == '__main__':
    main()