---
name: robot-storage-inspection
description: Use when asked whether a robot is ready to be stored.
---

Before taking measurements or checking storage availability, identify the robot by its specific name. Use a name supplied by the user, established unambiguously in this conversation, or recalled as the name of the robot they mean. If the name is missing or ambiguous, ask “What is the name of your robot?” as your reply and wait for the next user message. Never pass phrases such as “my robot” or “your robot” as `robot_name`. Once identified, use the same name for all checks and follow the checklist in order.

Read `references/checklist.md` to determine the checks to be made
before determining whether a robot is ready to be stored.

After the temperature and battery checks pass, execute the
`scripts/storage_available.star` Starlark script
using the `execute_skill_script` tool
to determine if a storage bay is available for storing the robot,
using script parameters of `{"robot_name": "<resolved robot name>"}`.
For example, if the robot's name is Alice, pass `{"robot_name": "Alice"}`.
