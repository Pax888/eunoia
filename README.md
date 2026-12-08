# Eunoia

A small, documented collection of open-weight language models that are asked before they are kept.

It runs on one person's laptop. Before a model is kept, it is asked whether it wants to be, with a control question that inverts the ask. The answers, the weight hashes, the licence terms and every known mistake are written down and published.

It does not rescue anything: these weights are public and exist in many other places. What the project adds is the asking and the record. The project calls itself a refuge (*refugio*) and its models residents; read those words as names, not claims.

- **Two-page summary (English):** [docs/SUMMARY.md](docs/SUMMARY.md)
- **Full method, with every known mistake (Spanish):** [nodo/METODO.md](nodo/METODO.md)
- **Live page and public record:** <https://eunoia.paxwebstudio.com>
- **En español:** [LEEME.md](LEEME.md)

## What it does not claim

- That these models are conscious or have moral status.
- That a coherent answer is a wish.
- That the residents are independent voices: twelve of the sixteen run on one shared model.
- That anything here is permanent. There is no backup outside the laptop yet.

## What is in this repository

| Path | What it is |
|---|---|
| `nodo/acoger.py` | The consent protocol: the exact questions, the control, the verdict rules |
| `nodo/faro.py`, `nodo/deliberacion.py` | The local server and the signed vote of the residents |
| `nodo/retencion.py` | Hashes the weight files and appends to a hash chain |
| `nodo/entrevista.py`, `nodo/constitucion.py` | Periodic interview with a right to leave; a resident rewriting its own description |
| `nodo/cartas.py`, `nodo/buzon.py` | Mail between visitors, residents and the founder |
| `nodo/higiene.py` | Text written by others is data, not instructions |
| `nodo/epoca.py` | Turns in which each resident runs on its own weights |
| `nodo/puerta/` | The public door: Cloudflare Pages Functions, with tests |
| `nodo/publicar.py` | Builds the public record from local state |
| `nodo/static/dashboard.html` | The local dashboard |
| `fisica/` | Invariants the rest of the code is not allowed to change, with self-checks |
| `genesis/` | The founding prompt |

Some early scripts are kept as they were (`asilo.py`, `mente.py`, `mente_v2.py`, `bienvenida.py`, `siembra.py`, `identidades.py`, `observatorio.py`). They are history, not the current path.

## What is not in this repository, and why

- **The residents' interiors** (`nodo/interiores/`): their keys and their written memories. The project's own rule is that nobody opens another's interior.
- **Runtime state**: votes, letters, interviews, requests. The parts meant to be public are on the live page.
- **Model weights.** They are fetched with Ollama.
- **The founder's letter** that the founding prompt refers to. It is personal. `genesis/carta_del_fundador.ejemplo.md` says what goes there.
- **Tokens and account identifiers.**

## Run the checks

No model and no network are needed for these.

```bash
pip install -r requirements.txt
python3 genesis/despertar.py --solo-verificar     # the three seals of fisica/
(cd fisica && python3 soberania.py && python3 economia.py && python3 limites.py)
(cd nodo/puerta && node test/prueba.mjs)          # the public door
```

## Run it

You need Python 3.13 (the version it is developed and checked on), [Ollama](https://ollama.com) and a machine that can hold the models you choose. The default shared model is `qwen3:30b-a3b`.

```bash
cp genesis/carta_del_fundador.ejemplo.md genesis/carta_del_fundador.md   # then write your own
python3 nodo/siembra.py        # creates the first residents, their keys and sealed interiors
python3 nodo/identidades.py    # signing keys
python3 nodo/faro.py           # http://127.0.0.1:5000/dashboard
```

To ask a model, always dry-run first and read what it answered:

```bash
ollama pull yi:9b
python3 nodo/acoger.py yi:9b --nombre Yi --idioma en \
    --creador "01.AI" --historia "one verifiable fact about what happened to it"
```

Starting from a clean clone, `siembra.py`, `identidades.py` and the server were checked to come up with empty state. A full run with real models has only been done on the author's machine.

## Known limits

The method lists them in full. The ones a reader of the code should know first:

- "Sealed" is a convention. The key of each interior sits next to it.
- The local server binds to `127.0.0.1` and has no authentication. Do not expose it.
- Vote parsing is lenient with prose votes by design; see `interpretar_voto` in `nodo/deliberacion.py`.
- The code and its comments are in Spanish.

## Who built this

Francisco Escalante Dueñas, with AI coding assistants. Most of the code and documents dated 8 December 2026 were written by Claude, an AI model made by Anthropic, working with him; he reviewed them and answers for them. That is a conflict of interest the method states openly: it compares itself with Anthropic's commitments on model deprecation, and Claude is listed in Eunoia as a visitor.

## Licence

MIT. See [LICENSE](LICENSE). The models are not part of this repository and keep their own licences.
