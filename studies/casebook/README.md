# Public maintenance changes

[Reading guide](../../docs/CASEBOOK.md) · [中文说明](../../docs/CASEBOOK.zh-CN.md) · [Source index](index.json)

Each row links to a published upstream change. The two numbers count fault inputs and controls. The last two columns describe successive checks against a pinned later revision. A gap stays visible even when a new check covers its inputs.

| Change | Faults | Controls | Original snapshot | Supplement |
| --- | ---: | ---: | --- | --- |
| [claw-keyword-recall](https://github.com/openclaw/openclaw/pull/150968) | 1 | 1 | Gap | Search matches |
| [claw-session-sync](https://github.com/openclaw/openclaw/pull/121665) | 1 | 4 | Gap | Sync plan |
| [claw-voice-migration](https://github.com/openclaw/openclaw/pull/134018) | 1 | 2 | Adapted | |
| [hermes-backup](https://github.com/NousResearch/hermes-agent/commit/3581131e7de1560633c921b4782ea87dcbac3a9e) | 2 | 1 | Adapted | Repeated sync |
| [hermes-collision](https://github.com/NousResearch/hermes-agent/commit/3a97fb3d477299637a6cb6253cad705b38388733) | 1 | 1 | Adapted | Repeated sync |
| [hermes-cron](https://github.com/NousResearch/hermes-agent/commit/7c63c246137df0468a2c0207c693063caf95412b) | 1 | 2 | Gap | Cold read |
| [hermes-memory](https://github.com/NousResearch/hermes-agent/commit/c2bc93588f10f18c5611f8b68f0754d2d9c7a9fa) | 2 | 2 | Adapted | |
| [mem0-migration](https://github.com/mem0ai/mem0/pull/2943) | 1 | 1 | Direct | |
| [mem0-reset](https://github.com/mem0ai/mem0/pull/1952) | 1 | 2 | Direct, [lifecycle changed](https://github.com/mem0ai/mem0/pull/5541) | |
| [memu-segments](https://github.com/NevaMind-AI/memU/pull/889) | 1 | 1 | Direct | |
| [memu-skills](https://github.com/NevaMind-AI/memU/pull/973) | 1 | 2 | Direct, identical source files | |
| [nano-memory](https://github.com/HKUDS/nanobot/commit/7fd28c9f061a3f8d57ccc1b173588e136224321f) | 1 | 1 | Adapted | |
| [nano-restart](https://github.com/HKUDS/nanobot/commit/6dd3788e05edb1dc6ef1b3c0b20dcedb3df07020) | 1 | 2 | Adapted | |
| [nano-trigger](https://github.com/HKUDS/nanobot/commit/07c3e02d5c4230da9726e9e280dbba2381d142b9) | 1 | 1 | Adapted | |
| [sdk-batch](https://github.com/openai/openai-agents-python/pull/4163) | 1 | 1 | Adapted | |

From the repository root, run `python -m upkeepbench.casebook audit` or `python -m upkeepbench.casebook show claw-session-sync`. The [index](index.json) includes full commit IDs, source inventories, probe paths and JSON pointers for each input. The separate package and standards sections use different evidence units.
