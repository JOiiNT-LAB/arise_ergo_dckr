# ARISE Ergo v2: stato e piano per continuare

Aggiornato il 2026-12-19, a fine sessione in `~/Projects/arise_ergo_dckr`. Da qui in avanti si
lavora in **`~/Projects/arise_ergo_v2`** (questa cartella). Piano di partenza:
`~/.claude/plans/sharded-riding-sedgewick.md`.

## Come ripartire

```bash
code ~/Projects/arise_ergo_v2
```

Nella nuova sessione di Claude Code: *"leggi docs/PIANO-v2.md e continua dal punto 1 dei prossimi
passi"*.

## Regole che valgono sempre

- **`~/Projects/arise_ergo_dckr` non si tocca**: è la v1 di lavoro quotidiano (branch
  `feature/ros4hri-ergo-advisor`, tag `v1.0.0`). I suoi container (`orion`, `mongodb`,
  `arise_ergo_dckr`, …) non si fermano né si avviano senza chiedere.
- Prove ROS sempre con **`ROS_DOMAIN_ID=77`**, mai 26.
- Lo stack FIWARE v1 e `arise_fiware` usano le stesse porte (1026, 3000, 4200, 5432, 8668, 27017):
  mai accesi insieme. Prima di avviare `arise_fiware` controllare `docker ps`.
- Push, tag, creazione o rinomina di repo su GitHub: **solo con l'ok esplicito dell'utente**.
- Il `main` di `ergo_pkg_py` (commit di Mario `7c4d925`) resta com'è: niente merge.

## Dove sta cosa

| Cartella | Repo (futuro nome GitHub) | Branch | Stato |
|---|---|---|---|
| `~/Projects/arise_ergo_v2` | `arise_ergo` (oggi `arise_ergo_dckr`) | `arise-v2` | solo locale |
| `components/arise_ergo_core` | `arise_ergo_core` (oggi `ergo_pkg_py`) | `arise-v2` | solo locale |
| `components/arise_ergo_msgs` | `arise_ergo_msgs` (nuovo) | `main` | solo locale, repo da creare |
| `components/hri_body_detect` | `ros4hri/hri_body_detect` | tag 3.4.1 | upstream, invariato |
| `~/Projects/arise_fiware` | `arise_fiware` (nuovo, condiviso con ARISE v2) | `main` | solo locale, repo da creare, nessun remote |

Docker (tutto fermo): immagine `arise_ergo_v2:jazzy` (container `arise_ergo_v2`), stack
`arise_fiware` (container `fiware_*`, volumi `arise_fiware_*`), baseline v1 (`v1b_*`, immagini
`arise_ergo_v1b:*`, servono solo per rimisurare la v1).

## Fatto

- **Fase 0, baseline v1**: [validation-v1-baseline.md](validation-v1-baseline.md), corse e script in
  `validation/`.
- **Fase 1, moduli separati**: `arise_ergo_core`, `arise_ergo_msgs`, `arise_fiware`; FIWARE nel
  tenant `arise_ergo` (schema CrateDB `mtarise_ergo`), registrato da `fiware/register.py`;
  `hri_face_detect` tolto.
- **Fase 2, Jazzy**: `Dockerfile.jazzy` (Vulcanexus jazzy 4.5.0), mediapipe 0.10.35; `hri_msgs`,
  `human_description` da apt; `hri_rviz` tolto. 161 test, confronto col corpo finto uguale alla v1.
- **Fase 3, DDS Enabler**: funziona su Jazzy **solo con l'ambiente Vulcanexus**
  (`/opt/vulcanexus/jazzy/setup.bash`, ora usato da immagine e script). `orion_bridge` resta il
  default perché il modulo DDS mappa un topic fisso su un'entità con un attributo annidato.

Dettagli e numeri: [validation-v2.md](validation-v2.md).

## Prossimi passi

1. **Decisioni prese il 2026-12-19**:
   - LLM: Ollama dell'host (systemd, porta 11434) con `gemma4:12b`; servizio `ollama` tolto dal
     compose (fatto: core `2b8e267`, integratore `63bb376`).
   - Lettura tf in `ergodata_calculator`: tutti i frame allo stesso istante, fatto e verificato
     (`v2d-run1..3`: MATCH, nessun campione di transizione; vedi
     `validation-v2.md`, *Transition samples*).
   - DDS Enabler: **rimandato, ma è un obiettivo della v2**, non un'alternativa facoltativa. La v2
     esiste per passare a Jazzy *e* al DDS Enabler, allineandosi ad ARISE v2. Va fatto prima della
     pubblicazione definitiva (`v2.0.0`), vedi punto 5bis. **DDS Enabler al posto di `orion_bridge`** (obbligatorio per la v2). Prove del 2026-12-19
   in `validation-v2.md` (*DDS Enabler: what a full replacement…*). Progetto proposto:
   - un nodo `selected_relay` ripubblica `ergo_data`, `rula_score`, `reba_score`, `ergo_alert` della
     persona seguita su topic fissi `/humans/bodies/selected/…`; argomento `use_dds_enabler`;
   - config DDS: i quattro topic sulla stessa entità `urn:ngsi-ld:ErgoData:operator` (attributi
     annidati), nel tenant di default;
   - subscription QuantumLeap nel tenant di default con `watchedAttributes: ["ergoData"]` e
     `fiware-service: arise_ergo`, tipo di entità diverso (es. `ErgoRecord`) per non mescolarsi con
     la tabella di `orion_bridge`;
   - `register.py` crea prima la tabella CrateDB con sottocolonne `double` (altrimenti 60.7 → 60);
   - dashboard Grafana che legge `ergorecord['…']`.
   Da decidere con l'utente: un Orion-LD condiviso ascolta **un solo dominio DDS** (Ergo 26, ARISE
   v2 30); `arise_fiware` passa a Orion-LD 1.14.0 con un config DDS che raccoglie i topic di tutti i
   progetti.
6. Per ARISE v2 (`~/Projects/ros2_arise_v2`): spostarlo su `arise_fiware` con un suo tenant e un suo
   `register.py` (README di `arise_fiware`, sezione *Adding a project*). È lavoro di quel repo.
