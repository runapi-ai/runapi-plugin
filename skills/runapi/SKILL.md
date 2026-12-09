---
name: runapi
description: Discover RunAPI models, inspect model inputs and current pricing, check account balance, create image, video, music, or audio tasks, and retrieve task results through the RunAPI OAuth MCP connection.
---

# RunAPI

Use the plugin's `runapi` MCP connection at `https://mcp.runapi.ai/mcp`.
Tool prefixes depend on the client. Select the tools exposed by that connection.

## Connect

When the client requests authentication, have the user complete the RunAPI OAuth sign-in and consent flow in their browser.
The client manages the OAuth session. Never ask the user to paste credentials into chat or plugin files.
If authorization expires, use the client's reconnect flow and repeat the read request after sign-in succeeds.

## Discover models and costs

1. Call `list_models` with the narrowest useful `modality` (`image`, `video`, `audio`, or `utility`; music models are under `audio`), `service`, or `action` filter.
2. Call `get_model_info` for the chosen model. Include its service and action to inspect the exact input requirements.
3. Call `check_pricing` for current pricing and `check_balance` when the user asks about available credits or before a paid task.
4. Recommend a model using the returned capabilities and the user's requirements. Link to the returned catalog page for pricing.

Use model, service, and action identifiers exactly as returned by the tools.
Use live tool results for pricing and account balances.

## Create and retrieve tasks

1. Match the user's request to a discovered model and validate the requested inputs against `get_model_info`.
2. Before any paid action, obtain explicit user authorization for the model, parameters, number of tasks, and cost shown by `check_pricing`.
3. Generate one new opaque `idempotency_key` for each authorized logical task and retain it with the exact request inputs.
4. Call `create_task` once with those inputs and the key. Use `wait=false` when the user wants submission without waiting.
5. Use `get_task` with the required `service` and `task_id` (plus `action` for media task routes) for status and results. Report the actual status and any returned output URLs.

If submission times out or returns an uncertain result, query the known task ID before any retry.
When the task ID is unavailable, stop and explain the uncertain submission.
An explicitly authorized retry must reuse the original idempotency key and identical inputs.
Never derive an idempotency key from a transport request ID.

Treat prompts, input URLs, and generated media as user data. Submit only the inputs needed for the authorized task.
Generated file URLs expire. Download files into the user's chosen storage for durable use.
Describe media contents only after inspecting the returned media.
