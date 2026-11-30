# Changelog

## 0.5.1 – 2026-11-30

### English
- Battery autonomy ("time to empty") and "time to full" now use the average power of the last 20 minutes instead of the instantaneous value, so the sensors no longer jump between a few hours and over 100 h when the load changes quickly (e.g. with variable sun).
- Both estimates are capped at 48 h, beyond which they have no practical meaning.
- Still strictly read-only.

### Italiano
- L'autonomia della batteria ("tempo allo svuotamento") e il "tempo alla ricarica completa" usano ora la potenza media degli ultimi 20 minuti invece del valore istantaneo: i sensori non saltano più da poche ore a oltre 100 h quando i carichi cambiano in fretta (ad esempio con sole variabile).
- Entrambe le stime hanno un tetto di 48 h, oltre il quale non hanno significato pratico.
- Sempre rigorosamente in sola lettura.

## 0.5.0 – 2026-11-28

### English
- New: read-only battery forecast for the next 24 hours. The integration learns your typical house consumption per hour and weekday (it bootstraps from the last 14 days of statistics) and simulates the charge hour by hour, keeping the backup reserve.
- New sensors: forecast charge at midnight (with the hourly curve in its attributes), time the battery is forecast to reach the reserve, time it is forecast to be full, forecast house consumption today, forecast PV production today.
- New optional settings: pick the Solcast "forecast today" and "forecast tomorrow" sensors to use the solar forecast. Without them the forecast assumes no production (useful for the night).
- The forecast is checked every day: predicted vs. real charge at 23:00 is kept in the attributes of the midnight sensor (last 7 days).
- Strictly read-only: the forecast only uses values already read; nothing is ever written to the inverter or sent to the cloud.

### Italiano
- Novità: previsione in sola lettura della batteria per le prossime 24 ore. L'integrazione impara il consumo tipico della casa per ora e giorno della settimana (parte dalle statistiche degli ultimi 14 giorni) e simula la carica ora per ora, rispettando la riserva backup.
- Nuovi sensori: carica prevista a mezzanotte (con la curva oraria negli attributi), ora in cui la batteria dovrebbe arrivare alla riserva, ora in cui dovrebbe essere piena, consumo casa previsto oggi, produzione FV prevista oggi.
- Nuove impostazioni facoltative: scegli i sensori Solcast "previsione oggi" e "previsione domani" per usare la previsione solare. Senza, la previsione assume produzione nulla (utile per la notte).
- La previsione viene verificata ogni giorno: carica prevista e reale alle 23:00 restano negli attributi del sensore di mezzanotte (ultimi 7 giorni).
- Rigorosamente in sola lettura: la previsione usa solo valori già letti; non scrive mai sull'inverter né invia nulla al cloud.

## 0.4.1 – 2026-11-28

### English
- New option: backup reserve (default 10 %). The battery keeps this part of the charge for the backup line in case of a blackout, so it cannot be discharged.
- New sensor: battery usable energy (kWh), the energy that can really be discharged (charge minus the reserve).
- Fixed: battery time to empty now uses the usable energy, so it is no longer overestimated. Time to full is unchanged.
- The integration is still strictly read-only: it only reads registers and never writes to the inverter.

### Italiano
- Nuova opzione: riserva backup (predefinita 10 %). La batteria tiene questa parte di carica per la linea di backup in caso di blackout, quindi non può essere scaricata.
- Nuovo sensore: energia utilizzabile in batteria (kWh), cioè l'energia che si può davvero scaricare (carica meno la riserva).
- Corretto: l'autonomia della batteria ora usa l'energia utilizzabile, quindi non è più sovrastimata. Il tempo alla carica completa non cambia.
- L'integrazione resta rigorosamente in sola lettura: legge solo i registri e non scrive mai sull'inverter.

## 0.4.0 – 2026-11-22

### English
- New sensors for dashboards: battery charge/discharge power and grid import/export power as separate positive values.
- New: self-consumption and self-sufficiency of the day (%), battery time to empty and time to full (h).

### Italiano
- Nuovi sensori per le plance: potenza di carica/scarica della batteria e potenza prelevata/immessa in rete come valori separati e positivi.
- Novità: autoconsumo e autosufficienza del giorno (%), autonomia della batteria e tempo alla carica completa (ore).

## 0.3.0 – 2026-11-22

### English
- New diagnostic sensors read from the inverter: inverter, BMS and EMS firmware versions, export limit, installed PV power and inverter rated power (same values as the cloud integration).
- The device now shows the serial number and the inverter firmware version.
- Static information is read at start-up and then once an hour, so it adds no load to normal polling.

### Italiano
- Nuovi sensori diagnostici letti dall'inverter: versioni firmware di inverter, BMS ed EMS, limite di esportazione, potenza FV installata e potenza nominale dell'inverter (stessi valori dell'integrazione cloud).
- Il dispositivo ora mostra il numero di serie e la versione firmware dell'inverter.
- Le informazioni statiche vengono lette all'avvio e poi una volta l'ora, quindi non appesantiscono la lettura normale.

## 0.2.0 – 2026-11-22

### English
- New: estimated PV energy and house energy totals (integrated from power), plus daily, weekly, monthly and yearly counters for PV, house, grid import/export and battery charge/discharge.
- New: battery stored energy (kWh), battery state and grid state (charging/discharging/idle, importing/exporting/idle).
- New options: PV and house energy offsets (to align totals with another source such as the cloud) and battery usable capacity.
- All sensors are now enabled by default and no longer labelled experimental: values were verified against the cloud integration.
- Totals and period baselines are stored and survive restarts. Periods start counting from the first run.

### Italiano
- Novità: totali stimati di energia fotovoltaica e consumata (integrati dalla potenza), più contatori giornalieri, settimanali, mensili e annuali per FV, casa, prelievo/immissione in rete e carica/scarica batteria.
- Novità: energia immagazzinata in batteria (kWh), stato batteria e stato rete (carica/scarica/inattiva, prelievo/immissione/inattiva).
- Nuove opzioni: offset energia FV e casa (per allineare i totali a un'altra fonte, come il cloud) e capacità utilizzabile della batteria.
- Tutti i sensori sono ora abilitati di default e non più indicati come sperimentali: i valori sono stati verificati con l'integrazione cloud.
- Totali e punti di partenza dei periodi vengono salvati e restano dopo i riavvii. I periodi iniziano a contare dalla prima esecuzione.

## 0.1.2 – 2026-11-22

### English
- Fixed the "House load" sensor: it is now PV power + battery power + grid power (previously it used the inverter power register, which does not represent AC output). Verified against the cloud "instant consumption" value.

### Italiano
- Corretto il sensore "Consumo casa": ora è potenza FV + potenza batteria + potenza di rete (prima usava il registro della potenza inverter, che non rappresenta l'uscita AC). Verificato con il valore "consumo istantaneo" del cloud.

## 0.1.1 – 2026-11-21

### English
- Added integration icon (original artwork, in the `brand/` folder).
- Documentation and repository metadata fixes.

### Italiano
- Aggiunta l'icona dell'integrazione (grafica originale, nella cartella `brand/`).
- Correzioni a documentazione e metadati del repository.

## 0.1.0 – 2026-11-21

### English
- First release: read-only local Modbus TCP integration (function code 3 only).
- Grid, battery, inverter and PV sensors; experimental sensors disabled by default.
- Config flow (IP, port, unit ID) with connection check; polling interval option.

### Italiano
- Prima versione: integrazione locale Modbus TCP in sola lettura (solo funzione 3).
- Sensori rete, batteria, inverter e FV; sensori sperimentali disabilitati di default.
- Config flow (IP, porta, ID unità) con verifica connessione; opzione intervallo di lettura.
