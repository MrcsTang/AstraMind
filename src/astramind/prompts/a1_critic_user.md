Given idea and constraints, return strict JSON with keys:
- phenomena_challenges (string): Key phenomena and challenges in the research domain.
- upgraded_ideas (array of exactly 5 objects, each with):
  - idea (string): The full upgraded research idea text.
  - improvement (string): What was changed or improved compared to the original idea.
  - pros (string): Key advantages and pain points this idea addresses.
  - risks (string): Potential risks, challenges, or limitations of this idea.
- selection_reason (string): Why the first idea is the recommended starting point.

idea: {idea}
metadata: {metadata}
recent_arxiv_titles: {recent_arxiv_titles}
github_related_repos: {github_related_repos}
