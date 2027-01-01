# stol-adapter-loom

A thin CLI adapter that lets a stol weave (or anything else) reach a ClickHouse Loom
deployment over HTTP — and the stand-in index and fixture used to test it without one.

Thread Flow's design has five nouns, and an **adapter** is how an app reaches outside
itself. This repo is the Loom-side adapter for the design loop: four Loom ops, wrapped in one
shell script, with the request shape the real deployment expects.

The name is `stol-adapter-loom` because the caller is `stol`. The script it ships is `loom`.

## The four ops

`loom` speaks to `$CLICKHOUSE_LOOM_URL/v1/<op>` and prints the JSON answer to stdout.

### `loom context-pack <task> [token_budget]`

The places and memories Loom holds for a task. Default `token_budget` is `2000`.

```sh
loom context-pack "rename size_of" 2000
```

POSTs to `/v1/code.context_pack`:

```json
{ "org": "hopecurrent", "namespace": "engineering", "agent": "design-loop",
  "task": "rename size_of", "token_budget": 2000 }
```

### `loom memories <path>`

The memories Loom keeps against one file path.

```sh
loom memories "src/domain/lib.rs"
```

POSTs to `/v1/memory.for_file`:

```json
{ "org": "hopecurrent", "namespace": "engineering", "agent": "design-loop",
  "path": "src/domain/lib.rs" }
```

### `loom symbol <name>`

The definition of one symbol in the code index.

```sh
loom symbol size_of
```

POSTs to `/v1/code.symbol`:

```json
{ "org": "hopecurrent", "namespace": "engineering", "name": "size_of" }
```

### `loom impact <name>`

The callers of a symbol, and the tests that name it.

```sh
loom impact size_of
```

POSTs to `/v1/code.impact`:

```json
{ "org": "hopecurrent", "namespace": "engineering", "name": "size_of" }
```

Each op exits `0` and prints the JSON answer on success. Any failure — a missing variable, a
non-Loom URL, a server that is down, an HTTP error, a body that is not JSON — exits `1` and
writes the reason to stderr.

## Environment

| variable | what it is |
|---|---|
| `CLICKHOUSE_LOOM_URL` | the Loom base URL, e.g. `http://localhost:7777` (required) |
| `CLICKHOUSE_LOOM_TOKEN` | the bearer token for that Loom (required) |

The adapter sends `Authorization: Bearer $CLICKHOUSE_LOOM_TOKEN` on every call. Every body
carries `org` and `namespace` (`hopecurrent` / `engineering`); `context-pack` and `memories`
also carry `agent` (`design-loop`). Those are fixed in the script.

**Token scope.** The token needs read access to the Loom code index (for
`code.context_pack`, `code.symbol` and `code.impact`) and to memories (for
`memory.for_file`), within the `hopecurrent` / `engineering` namespace. Every op is a read,
so no write scope is required.
Which scope names a given deployment grants is a property of that deployment; this adapter
only presents the token as a bearer and does not check scopes.

## Install

Requires `bash`, `curl` and `jq` on `PATH`.

Put `loom` on your `PATH`:

```sh
ln -s /path/to/stol-adapter-loom/loom ~/.local/bin/loom
# or copy it
install -m 0755 loom ~/.local/bin/loom
```

On Windows (Git Bash / MSYS) copy `loom` into a directory already on `PATH` (e.g.
`D:/hopecurrent/tools/bin/`), or add this repo to it.

Then:

```sh
export CLICKHOUSE_LOOM_URL=http://localhost:7777
export CLICKHOUSE_LOOM_TOKEN=…
loom context-pack "rename size_of" 2000
```

## Test

`test/adapter-test` starts the stand-in index on a random free port, points the adapter at
it with a dummy token, and calls all four ops. It checks each answers with JSON of the expected
shape and exits `0`, that a missing token is refused, and that a dead server is refused with
a reason on stderr. The stand-in must be running for the test — the test starts it itself.

Requires `bash`, `curl`, `jq` and `node`.

```sh
./test/adapter-test
```

### Against the real Loom

`test/adapter-test` uses a stand-in, so it proves the adapter's REQUEST shape without a
server. `test/contract-test` proves the other half against a real one: it drives the adapter
against a running ClickHouse Loom — by default `http://localhost:7777` — and checks that each
of the four ops answers with the shape the deployment returns. `symbol` must have
`.definitions[0].symbol`, `impact` an `.impacted_symbols` array and a `.blast_radius_score`
number, `memories` a `.total` number, a `.hits` array and a `.rendered` string, and
`context-pack` a `.context` string. It then checks the adapter's failure handling: a missing
token, an unknown op and a dead server must each be a non-zero exit. Every check prints
`ok: <check>` or `FAIL: <check>`, and the suite exits `0` only when every check passes.

The token comes from `$CLICKHOUSE_LOOM_TOKEN`, or from a file named by `$LOOM_TOKEN_FILE`
(default `D:/hopecurrent/tools/tmp/loom-token.txt`). The real Loom must be up; the suite
reports that it is not and exits `1` rather than failing every check.

Requires `bash`, `curl` and `jq`.

```sh
./test/contract-test
```

## What is in here

| path | what it is |
|---|---|
| `loom` | the adapter CLI |
| `stand-in-index` | a Node.js server that mimics Loom's `POST /v1/<op>` API from the fixture |
| `fixture/tiny/` | the small Rust codebase the stand-in answers from |
| `test/adapter-test` | the adapter's own test, against the stand-in |
| `test/contract-test` | the suite that proves the adapter against a real Loom |

### The stand-in and its field names

`stand-in-index` answers the same ops the real Loom does, from `fixture/tiny`, with no server
of its own and no network. Run it directly:

```sh
node stand-in-index --port 7788
curl -s -X POST localhost:7788/v1/code.symbol -d '{"name":"size_of"}'
```

The real Loom names the budget `token_budget` and the file `path`, and wants `org`,
`namespace` and `agent` on every call. This stand-in **enforces those real names** on
`code.context_pack` and `memory.for_file`, so an adapter that copies the older `budget` and
`file` names is refused (`{"error":"missing token_budget"}`) rather than silently answered —
which is what makes `test/adapter-test` able to prove the adapter sends the right fields.

The stand-in and `fixture/tiny/` were copied from `weave-is-it-too-big` (`test/stand-in-index`
and `test/fixture/tiny`) when this repo was cut. The originals stay there until this repo is
proven; then they are removed from the other repo.
