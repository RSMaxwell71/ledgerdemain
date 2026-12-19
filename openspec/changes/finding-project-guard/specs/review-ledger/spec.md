## ADDED Requirements

### Requirement: A finding is filed only under a run of its own project
`review-ledger finding add --run N` SHALL refuse, with a non-zero exit and a message that
names both projects, when run N's project differs from the finding's project, and SHALL
write nothing in that case. The finding's project SHALL be `--project P` when given, and
otherwise the current git repo's project as `git_project()` reports it.

#### Scenario: Wrong project
- **WHEN** run 7's project is RSMaxwell71/eruduin-RPG and `finding add --run 7` runs in the plasma-keeper repo
- **THEN** it exits non-zero, names both projects, and the findings table is unchanged

#### Scenario: Same project
- **WHEN** run 7's project is RSMaxwell71/eruduin-RPG and `finding add --run 7` runs in the eruduin-RPG repo
- **THEN** the finding is written as before

#### Scenario: Filed from outside the repo
- **WHEN** `finding add --run 7 --project RSMaxwell71/eruduin-RPG` runs in any folder
- **THEN** the check uses the given project, and the finding is written

### Requirement: Project names match across owner and case
Two project names SHALL match when they are equal ignoring case, or when one has no owner
part (no "/") and its repository name equals the other's, ignoring case. A run with no
project recorded SHALL accept a finding from any project.

#### Scenario: Greptile run with a bare repository name
- **WHEN** run 9's project is eruduin-RPG and the finding's project is RSMaxwell71/eruduin-RPG
- **THEN** the finding is written

#### Scenario: Names differ only in case
- **WHEN** run 7's project is RSMaxwell71/eruduin-RPG and the finding's project is rsmaxwell71/Eruduin-rpg
- **THEN** the finding is written

#### Scenario: Same repository name under different owners
- **WHEN** run 7's project is alice/eruduin-RPG and the finding's project is bob/eruduin-RPG
- **THEN** it exits non-zero, names both projects, and the findings table is unchanged

#### Scenario: Run with no project
- **WHEN** run 5 has no project recorded
- **THEN** `finding add --run 5` writes the finding from any folder
