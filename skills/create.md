# Create v1
Input: validated, resolved Brief or VideoPlan and optional selected channel profile. Use the general production guide, the selected channel editorial guide, the planner prompt in prompts/v1 and
validate the output against the VideoPlan contract. Scene captions must reproduce
the continuous narration in order. Use the configured voice adapter, check audio
duration and generate Remotion props per run. Render the MP4 in a unique job
directory. Preserve the plan, props and execution manifest. Never publish.
Phase 1: a single planning call or existing plan, voice and render pipeline.
Phase 2: script critic and visual critic with bounded revision loops. See production
guide and review specification; do not represent the loops as currently executable.
