## SunPower Reserve Local 0.5.0

### English
- **Battery forecast (read-only):** learns your consumption per hour and weekday and simulates the charge for the next 24 h, keeping the backup reserve.
- **New sensors:** forecast charge at midnight (hourly curve in attributes), forecast reserve reached, forecast full, forecast house consumption today, forecast PV production today.
- **Optional:** select the Solcast "forecast today/tomorrow" sensors in the options to include the solar forecast.
- **Daily check:** predicted vs real charge at 23:00 is kept in the attributes (last 7 days).
- Still strictly read-only: nothing is written to the inverter.

### Italiano
- **Previsione batteria (sola lettura):** impara i consumi per ora e giorno della settimana e simula la carica per le prossime 24 h, rispettando la riserva backup.
- **Nuovi sensori:** carica prevista a mezzanotte (curva oraria negli attributi), previsione riserva raggiunta, previsione batteria piena, consumo casa previsto oggi, produzione FV prevista oggi.
- **Facoltativo:** nelle opzioni scegli i sensori Solcast "previsione oggi/domani" per includere la previsione solare.
- **Verifica giornaliera:** carica prevista e reale alle 23:00 negli attributi (ultimi 7 giorni).
- Sempre in sola lettura: nulla viene scritto sull'inverter.
