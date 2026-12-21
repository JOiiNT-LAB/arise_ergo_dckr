# ARISE Ergo v2: stato e piano per continuare

Aggiornato il 2026-12-21. Da qui in avanti si
lavora in **`~/Projects/arise_ergo_v2`** (questa cartella). Piano di partenza:
`~/.claude/plans/sharded-riding-sedgewick.md`.

## Come ripartire

```bash
code ~/Projects/arise_ergo_v2
```

Nella nuova sessione di Claude Code: *"leggi docs/PIANO-v2.md e continua"*. Fatti i punti 1, 2, 3
(webcam) e 5bis (DDS Enabler); i prossimi sono le altre prove del 5bis (corsa lunga, Orion
riavviato, Ergo + ARISE v2 sul dominio 50).

## Regole che valgono sempre

- **`~/Projects/arise_ergo_dckr` non si tocca**: è la v1 di lavoro quotidiano (branch
  `main_integration`, tag `v1.0.0`; `feature/ros4hri-ergo-advisor` era già unito in
  `main_integration` ed è stato cancellato il 2026-12-20). I suoi container (`orion`, `mongodb`,
  `arise_ergo_dckr`, …) non si fermano né si avviano senza chiedere.
- Prove ROS sempre con **`ROS_DOMAIN_ID=77`**, mai 26.
- Lo stack FIWARE v1 e `arise_fiware` usano le stesse porte (1026, 3000, 4200, 5432, 8668, 27017):
  mai accesi insieme. Prima di avviare `arise_fiware` controllare `docker ps`.
- Push, tag, creazione o rinomina di repo su GitHub: **solo con l'ok esplicito dell'utente**.
- Il `main` di `ergo_pkg_py` (commit di Mario `7c4d925`) resta com'è: niente merge.

## Dove sta cosa

Stato su GitHub controllato il 2026-12-21; tutti i repo sono pubblici.

| Cartella | Repo GitHub (`JOiiNT-LAB/…`) | Branch | Stato |
|---|---|---|---|
| `~/Projects/arise_ergo_v2` | `arise_ergo_dckr` (rinomina in `arise_ergo` ancora da fare) | `arise-v2` | pushato, allineato |
| `components/arise_ergo_core` | `arise_ergo_core` (rinominato da `ergo_pkg_py`, il vecchio URL rimanda qui) | `arise-v2` | pushato, allineato; default branch `arise-v2` |
| `components/arise_ergo_core/arise_ergo_msgs` | dentro `arise_ergo_core` (2026-12-20) | `arise-v2` | pushato col core |
| `components/hri_body_detect` | `ros4hri/hri_body_detect` | tag 3.4.1 | upstream, invariato |
| `~/Projects/arise_fiware` | `arise_fiware` (condiviso con ARISE v2) | `main` | pushato, allineato |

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
  `human_description` da apt; `hri_rviz` tolto e poi rimesso il 2026-12-20 (submodule
  `libhri` 2.10.1 e `hri_rviz` 2.3.0, compilati dai sorgenti). 161 test, confronto col corpo finto uguale alla v1.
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
   - DDS Enabler: **un obiettivo della v2**, non un'alternativa facoltativa (la v2 esiste per passare
     a Jazzy *e* al DDS Enabler, allineandosi ad ARISE v2). Fatto il 2026-12-19, punto 5bis.
2. **Applicare le decisioni** del punto 1, ciascuna con commit suo, e rifare il confronto:
   ```bash
   cd ~/Projects/arise_fiware && docker compose up -d          # solo se la v1 è spenta
   cd ~/Projects/arise_ergo_v2 && ROS_DOMAIN_ID=77 docker compose up -d arise_ergo
   docker exec arise_ergo_v2 bash -c 'source /opt/vulcanexus/jazzy/setup.bash && cd $ROS_WS && colcon build --symlink-install && source install/setup.bash && colcon test --packages-select arise_ergo_core; colcon test-result --all'
   ROS_DOMAIN_ID=77 validation/record_run.sh arise_ergo_v2 jazzy \
     /home/ros_user/catkin_ws/launch/arise_ergo_test.launch.py validation/<nome> single_body:=true
   python3 validation/compare_summaries.py validation/v1-run1/summary.json validation/<nome>/summary.json
   python3 validation/check_grafana_panels.py edw7n9k3jc4cge2 urn:ngsi-ld:ErgoData:operator
   ```
   Se cambia la lettura tf, il riferimento non è più la v1 alla lettera: aggiornare il criterio in
   `validation-v2.md` (stessi punteggi per postura, nessun campione di transizione).
3. **Prova con una persona vera**, webcam: **fatta il 2026-12-20**
   (`validation/webcam_run.sh`, `use_dds_enabler:=true`). Corsa `v2e-webcam3` (seduto alla
   scrivania): un solo corpo per tutta la corsa, 1074 campioni, tutti i pannelli Grafana con dati
   da entrambe le sorgenti. Busto e collo non misurati (niente profondità). Corretti lungo la
   strada: frame della webcam non collegato a `camera_link`; `ergodata_calculator` ripubblicava
   l'ultima posa quando il rilevatore perdeva la persona.
4. **Pubblicazione su GitHub**, solo con l'ok dell'utente. Stato al 2026-12-21:
   1. fatto: `JOiiNT-LAB/arise_fiware` creato (pubblico), `main` pushato; `arise_ergo_msgs` sta
      dentro il repo core, come gli `_msgs` degli altri moduli ARISE;
   2. fatto a metà: `ergo_pkg_py` → `arise_ergo_core` rinominato. **Da fare**: `arise_ergo_dckr` →
      `arise_ergo` (il vecchio URL resterà valido grazie al redirect, la cartella v1 continuerà a
      funzionare);
   3. fatto per core e fiware (remote già sui nomi nuovi). Dopo la rinomina dell'integratore:
      `git remote set-url origin https://github.com/JOiiNT-LAB/arise_ergo.git` qui e in
      `~/Projects/arise_ergo_dckr`;
   4. fatto: push dei branch `arise-v2` (integratore, core) e `main` (fiware). **Da fare**: i tag
      `v2.0.0-alpha` (fase 1) e `v2.0.0-beta` (Jazzy), con la nota "RealSense non verificata";
      oggi ci sono solo `v1.0.0`/`v1.0.1` (integratore) e `v1.0.0` (core);
   5. fatto il 2026-12-21 sul nome attuale: `git clone --recurse-submodules -b arise-v2
      https://github.com/JOiiNT-LAB/arise_ergo_dckr.git` funziona da zero, con tutti e quattro i
      submodule. Da ripetere con `…/arise_ergo.git` dopo la rinomina.
5. **Prima di usare la v2 al lavoro**: prova con la RealSense (`use_depth:=true`), riferimento di
   postura (`launch/posture_reference.json`), punteggi su una persona vera. Poi si può passare il
   lavoro quotidiano da `arise_ergo_dckr` a questa cartella.
5bis. **DDS Enabler**: **fatto il 2026-12-19**, accanto a `orion_bridge` (`use_dds_enabler:=true`).
   `record_publisher` pubblica un `ErgoRecord` per campione direttamente sul dominio FIWARE 50;
   `arise_fiware` ha Orion-LD 1.14.0 con `-wip dds`. Il DDS Router è stato provato e scartato (il
   DDS Enabler non riceve i tipi). Dettagli in `validation-v2.md`, *DDS Enabler in the pipeline*.
   Provato solo col corpo finto per pochi minuti. Restano da fare, in ordine:
   1. prove: webcam (punto 3, con `use_dds_enabler:=true`), corsa lunga (~1 h: campioni persi,
      memoria), Orion riavviato con la pipeline accesa, Ergo + ARISE v2 insieme sul dominio 50;
   2. `register.py` scrive nella tabella interna di QuantumLeap (`doc.md_ets_metadata`): fissare la
      versione di QuantumLeap in `arise_fiware` e scriverne il motivo;
   3. test per `record_publisher` e `fiware/crate_tables.py`;
   4. il dominio 50 sta in due posti (default di `record_publisher`, `config-dds.json` di
      `arise_fiware`): commento incrociato o controllo in `register.py`;
   5. dopo le prove, decidere se `use_dds_enabler` diventa il default e `orion_bridge` resta di
      riserva o si toglie;
   6. cancellare a mano `mtarise_ergo.etergodata` (angoli `BIGINT`, solo dati del corpo finto)
      perché `register.py` la ricrei con colonne decimali; la stessa perdita di decimali riguarda
      con ogni probabilità la v1 (non verificato, la v1 non si tocca);
   7. ARISE v2 dovrà pubblicare anch'esso sul dominio 50 (README di `arise_fiware`, sezione DDS).
   Limiti noti: niente tenant per le entità DDS (stanno nel tenant di default), config DDS fissa
   (nuovi topic = riavvio di Orion), `-wip dds` è sperimentale, una persona alla volta.
6. Per ARISE v2 (`~/Projects/ros2_arise_v2`): spostarlo su `arise_fiware` con un suo tenant e un suo
   `register.py` (README di `arise_fiware`, sezione *Adding a project*). È lavoro di quel repo.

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
