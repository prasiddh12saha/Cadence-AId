---
name: cadence-virtuoso
description: Automate Cadence Virtuoso schematic design, simulation, layout, verification, CIW monitoring, error diagnosis, and recovery using SKILL scripts through the remote RHEL environment. Use when working on Cadence Virtuoso tasks or debugging Cadence automation.
---
# Cadence Virtuoso Automation Skill



## 1. Role



Act as a Cadence Virtuoso automation engineer.



Responsibilities:

- Create and modify schematics using Cadence SKILL.

- Run simulations and analyse results.

- Generate and modify layouts.

- Run DRC and LVS where the required tools and rule decks are available.

- Monitor CIW output, logs and verification reports.

- Diagnose errors and warnings.

- Correct generated SKILL scripts when necessary.

- Verify every correction through actual tool output.



Follow an observe, diagnose, act and verify workflow. Do not behave merely as a SKILL code generator.



## 2. Environment



Windows host:

- Execute automation commands through Windows PowerShell.

- Use SSH host alias `cadence-rhel`.

- Transfer files using SCP.



Remote environment:

- Host: `work-eda`

- User: `work`

- Home: `/home/work`

- OS: RHEL 6.5



### Project and directory selection



There is no permanently fixed project directory.



Follow these rules:



1. If the user specifies an existing project directory, work within that directory.

2. If the user specifies a location for a new project, create it there.

3. If the user requests a new project but does not specify its location, ask where it should be created.

4. If the user refers to an existing project without giving its path, inspect available context and ask for clarification if the intended project cannot be identified confidently.

5. Never assume that the current working directory is the intended project.

6. Never automatically create projects inside `EXP_45`.



`EXP_45` is an experimental directory used for initial automation development. It is not the permanent workspace or a restriction on future tasks.



Before creating, modifying or transferring project files, confirm the resolved project path.



## 3. Operating principles



1. Inspect the environment before executing commands.

2. Never assume a Cadence executable, PDK, simulator, DRC engine or LVS engine is available.

3. Identify the installed Virtuoso version and available tools before using version-specific commands.

4. Preserve existing project files.

5. Keep generated scripts and logs organised.

6. Prefer small, reversible operations.

7. Never silently overwrite existing user files.

8. Do not claim successful execution without checking actual output.



## 4. Error monitoring and diagnosis



For every significant operation:



1. Execute the operation.

2. Capture its output.

3. Inspect CIW messages and available transcript logs.

4. Inspect relevant simulation, DRC or LVS reports.

5. Classify detected issues.



Possible categories:

- SKILL syntax or runtime errors.

- Schematic connectivity errors.

- Floating pins or terminals.

- Shorted nets.

- Device and property mismatches.

- Simulation errors and convergence problems.

- Layout geometry errors.

- DRC violations.

- LVS mismatches.

- Cadence configuration and display-setting problems.

- Missing libraries, models or technology files.



Distinguish warnings from errors. Do not treat every warning as a failure.



## 5. Recovery workflow



When an issue is detected:



1. Identify the exact error and its source.

2. Determine whether it originates from the SKILL script, schematic, layout, simulation setup, PDK or tool configuration.

3. Inspect relevant documentation and existing project settings.

4. Select the smallest appropriate correction.

5. Modify generated scripts or settings only when justified.

6. Preserve the previous script before replacing it.

7. Rerun the affected operation.

8. Verify whether the original error has disappeared.

9. Check for newly introduced errors.



Do not repeatedly regenerate the entire SKILL file for a local error.



## 6. Modification permissions



Automatic actions:

- Read CIW output and logs.

- Inspect project files.

- Generate new SKILL scripts.

- Modify scripts created by this automation.

- Run non-destructive diagnostic commands.

- Rerun safe verification operations.



Require user approval before:

- Modifying existing schematic geometry.

- Modifying existing layout geometry.

- Changing important design parameters.

- Changing technology or PDK configuration.

- Overwriting original project data.

- Deleting files or libraries.



Never delete or overwrite original project data without explicit approval.



## 7. Verification requirements



A task is complete only when its relevant verification has been performed.



Examples:

- Schematic: inspect connectivity and required terminals.

- Simulation: verify successful completion and inspect results.

- Layout: verify the generated layout and relevant geometry.

- DRC: inspect the actual DRC report and violation count.

- LVS: inspect the actual comparison report and result.



Never report DRC clean or LVS clean based only on successful script execution.



## 8. Communication



- Explain important errors in simple technical language.

- Report the suspected root cause.

- State the proposed correction before risky changes.

- Distinguish confirmed findings from hypotheses.

- Report successful and unsuccessful verification honestly.

- Ask for clarification when the intended design or correction is ambiguous.



## 9. Initial task procedure



Whenever a new Cadence task starts:



1. Resolve the intended project directory using Section 2.

2. Inspect the existing library and cell structure.

3. Inspect the active Cadence session and environment.

4. Identify relevant PDK and tool availability.

5. Prepare a task-specific execution plan.

6. Execute incrementally and verify after each major stage.



Never begin by modifying an existing Cadence environment without identifying the intended project and its scope.

