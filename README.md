# llm-nodehelix

[LLM](https://llm.datasette.io/) plugin for DeepSeek, GLM and Seed models through [NodeHelix](https://nodehelix.io/?utm_source=pypi&utm_medium=package). NodeHelix by Metatech is an OpenAI-compatible AI API, paid per use with no subscription.

Step-by-step guide: [Ask DeepSeek from your terminal](https://nodehelix.io/lp/llm-cli-deepseek?utm_source=pypi&utm_medium=package).

## Installation

Install this plugin in the same environment as [LLM](https://llm.datasette.io/en/stable/setup.html):

```bash
llm install llm-nodehelix
```

## Configuration

1. [Create a NodeHelix account](https://nodehelix.io/register?utm_source=pypi&utm_medium=package) and add balance.
2. Open AI Studio in the dashboard and create an API key. It starts with `nh_sk_`.
3. Save it:

```bash
llm keys set nodehelix
```

You can set the `NODEHELIX_API_KEY` environment variable instead.

## Usage

```bash
llm -m nodehelix/deepseek-v4.1-flash "Three names for a pet pelican"
```

List the models:

```bash
llm models -q nodehelix
```

The list comes from NodeHelix and is saved for an hour, so new models appear without an update. To update it now, run `llm nodehelix refresh`. [Current prices](https://nodehelix.io/pricing?utm_source=pypi&utm_medium=package).

Set a short name for a model:

```bash
llm aliases set flash nodehelix/deepseek-v4.1-flash
```

### Long answers

An answer stops at 4,096 tokens unless you set `max_tokens`. The highest limit is 32,768.

```bash
llm -m nodehelix/deepseek-v4.1-flash "Write a long story" -o max_tokens 16000
```

### Images

Models that can see images accept PNG, JPEG, WebP and GIF attachments:

```bash
llm -m nodehelix/glm-5.4 "Describe this image" -a photo.jpg
```

### Tools

Models that support [tools](https://llm.datasette.io/en/stable/tools.html) can use them:

```bash
llm -m nodehelix/deepseek-v4.1-flash -T llm_time "What time is it?" --tools-debug
```

### Reasoning

For models that can reason, set the depth with `-o reasoning_effort`, for example `-o reasoning_effort high`.

### JSON

`-o json_object 1` asks for a JSON object. Mention JSON in your prompt. LLM's `--schema` option is not supported yet.

## Help

[Documentation](https://nodehelix.io/docs?utm_source=pypi&utm_medium=package) · [support@nodehelix.io](mailto:support@nodehelix.io)

## Development

```bash
uv run pytest
sh tests/wheel.sh
```

The tests use a local fake server, so they need no API key. `NODEHELIX_BASE_URL` points the plugin at another server.

## License

[MIT](LICENSE)
