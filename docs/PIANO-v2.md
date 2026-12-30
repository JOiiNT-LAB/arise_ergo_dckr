# ARISE Ergo v2: stato e piano per continuare

Aggiornato il 2026-12-30. Si lavora in **`~/Projects/arise_ergo_v2`** (questa cartella), branch
`arise-v2`. Come si usa: [README](../README.md); dettagli: [reference.md](reference.md). Prove e numeri: [validation-v2.md](validation-v2.md).

## Regole che valgono sempre

- **`~/Projects/arise_ergo_dckr` non si tocca**: è la v1 di lavoro quotidiano (branch
  `main_integration`, tag `v1.0.1`). I suoi container (`orion`, `mongodb`,
  `arise_ergo_dckr`, …) non si fermano né si avviano senza chiedere.
- Prove ROS sempre con **`ROS_DOMAIN_ID=77`**, mai 26.
- Lo stack FIWARE v1 e `arise_fiware` (submodule `components/arise_fiware`) usano le stesse porte (1026, 3000, 4200, 5432, 8668, 27017):
  mai accesi insieme. Prima di avviare `arise_fiware` controllare `docker ps`.
- Push, tag, creazione o rinomina di repo su GitHub: **solo con l'ok esplicito dell'utente**.
- Il `main` di `arise_ergo_core` (commit di Mario `7c4d925`) resta com'è: niente merge.

## Dove sta cosa

I repo sono pubblici, su GitHub sotto `JOiiNT-LAB/` (tranne quello upstream).

| Cartella | Repo GitHub | Branch |
|---|---|---|
| `~/Projects/arise_ergo_v2` | `arise_ergo_dckr` (rinomina in `arise_ergo` ancora da fare) | `arise-v2`; il default del repo è ancora `main_integration` (v1) |
| `components/arise_ergo_core` | `arise_ergo_core`, con dentro `arise_ergo_msgs` | `arise-v2` |
| `components/arise_fiware` | `arise_fiware`, condiviso con ARISE v2 | `main` |
| `components/hri_body_detect` | `ros4hri/hri_body_detect` | tag 3.4.1, invariato |
| `components/libhri`, `components/hri_rviz` | upstream ROS4HRI | 2.10.1 e 2.3.0, invariati |

Docker: immagine `arise_ergo_v2:jazzy` (container `arise_ergo_v2`), stack `arise_fiware` (container
`fiware_*`, volumi `arise_fiware_*`), baseline v1 (`v1b_*`, `arise_ergo_v1b:*`, solo per rimisurare la v1).

## Fatto

- **Base** (2026-12-19/20): moduli separati, ROS 2 Jazzy, DDS Enabler, LLM con l'Ollama dell'host
  (`gemma4:12b`), prova con una persona e la webcam (senza profondità: busto e collo non misurati).
- **2026-12-21**: soglie 5 e 6 in un posto solo, validità delle misure, `session_id` e metriche per
  sessione, reazione del robot agli alert.
- **2026-12-30**:
  - alert e robot: un punteggio non misurato non abbassa mai l'alert; il robot resta lento se la persona
    o la telecamera spariscono; tabella A del REBA corretta;
  - `orion_bridge` tolto: il DDS Enabler è l'unica via verso FIWARE;
  - starter kit: `arise_fiware` è un submodule, Quick start in 5 passi, servizi solo su `127.0.0.1`;
  - Grafana: il menu *Body* era rotto (dashboard vuoto nel browser), corretto; ciò che non è misurato
    appare come *Not measured* o come stima in grigio, non più come OK;
  - il campione vecchio che Orion-LD rimanda a ogni avvio non falsa più le sessioni;
  - webcam riprovata con una persona: dati fino a Grafana, tutti stimati (manca la profondità);
  - `arise_fiware` ed Ergo non conoscono l'interno l'uno dell'altro: `register.py` consegna topic DDS e
    tipi della tabella con i comandi `dds-topics` e `typed-table` dello stack; in comune restano il
    dominio 50, le porte e i nomi dei container. Le cose di Ergo per lo stack sono in `fiware_ergo/`;
  - test di `fiware_ergo/` e CI in questo repo e nel core.

## Prossimi passi

1. **Prima di usare la v2 al lavoro**, con l'hardware: RealSense (`./start.sh`), riferimento di postura,
   punteggi su una persona vera. Poi il lavoro quotidiano può passare da `arise_ergo_dckr` a qui.
2. **DDS**: corsa di ~1 h (campioni persi, memoria); Ergo e ARISE v2 insieme sul dominio 50.
3. **Installazione da zero** su un altro PC, compresa la costruzione dell'immagine.
4. **GitHub**, solo con l'ok dell'utente: rinomina `arise_ergo_dckr` → `arise_ergo` (il vecchio URL
   rimanda al nuovo; poi `git remote set-url origin https://github.com/JOiiNT-LAB/arise_ergo.git` qui e
   in `~/Projects/arise_ergo_dckr`, e l'URL nel Quick start), tag della v2 con la nota "RealSense non
   verificata", branch di default.
5. **ARISE v2** (`~/Projects/ros2_arise_v2`): spostarlo su `arise_fiware` (README di `arise_fiware`,
   *Adding a project* e *DDS*). È lavoro di quel repo.
6. La tabella `mtarise_ergo.etergodata` ha solo vecchi dati di prova e non la legge più nessuno: si può
   cancellare a mano.

Limiti noti del DDS Enabler: niente tenant (entità nel tenant di default), nuovi topic o campi =
riavvio di Orion-LD, `-wip dds` è sperimentale, una persona alla volta. Prima di cambiare
versione di QuantumLeap: `components/arise_fiware/quantumleap/test.sh`.

## CH3, robot collaborativi (ergonomia): cosa resta per la DoA (aggiunto il 2026-12-21)

1. **Il robot reagisce a ergo_alert**: fatto. Nodo `ergo_robot_reaction`
   (`use_robot_reaction:=true`, Ergo con `ROS_DOMAIN_ID=30` come ARISE v2), sul livello peggiore
   tra le persone: con WARNING (e CRITICAL) porta a 0.5 il parametro `speed_scale` di
   `ik_trajectory_node` (nuovo in `arise_arm_controller`, letto a ogni traiettoria: rallenta dal
   movimento successivo), con OK lo riporta a 1; entrando in CRITICAL chiama `/stop_sequence`; a
   ogni cambio pubblica un testo su `/operator_notice` (`std_msgs/String`), che
   `arise_operator_web` mostra nel log della chat. Solo interfacce standard: ARISE non dipende da
   Ergo, Ergo conosce solo nomi configurabili. Non provato col braccio vero. Far prendere il pezzo
   al robot passa dalla chat ("prendi …"), che esiste già.
2. **Test con operatori veri** (2-3 persone, montaggio quadro elettrico, prima senza e poi con il
   robot). Ogni corsa con il suo `session_id` (`./start.sh session_id:=op1_task1`), poi
   `validation/session_metrics.py op1_task1`: durata, % del tempo valido con RULA >= 5, tempo in
   ogni livello di alert, tempo fuori vista (fatto il 2026-12-21). Da fare: protocollo, consenso
   informato, le corse.
3. **Validazione con un ergonomo**: alcune posture valutate RULA a mano contro `rula_score` nello
   stesso istante (tabella: postura, istante, esperto, sistema). Trovare l'esperto. Se coincidono,
   le soglie (`critical_threshold` 6) non sono più "pending expert review".
