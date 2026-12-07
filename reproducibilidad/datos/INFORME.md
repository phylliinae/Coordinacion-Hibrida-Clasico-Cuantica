# Validación de la v4 con entrelazamiento W

Latencia virtual en microsegundos, condicionada al éxito. Arranque se cobra aparte: selección y establecimiento de roles. Leaderless selecciona dentro de cada operación.

Mensajes y rondas son promedios por ejecución (lote). Las rondas sumadas del lote representan trabajo de comunicación, no la duración crítica del lote concurrente. operaciones.csv contiene las rondas de cada escritura, incluyendo su selección.

| Escenario | Mecanismo | Variante | Éxitos / operaciones | Arranque µs | Latencia µs | Mensajes clásicos | Subsistemas | Rondas acumuladas |
|---|---|---|---:|---:|---:|---:|---:|---:|
| ideal_3 | lider_unico | clasico | 30/30 | 35.000 | 35.200 | 53.0 | 0.0 | 17.0 |
| ideal_3 | lider_unico | hibrido | 30/30 | 52.700 | 35.200 | 90.0 | 5.0 | 20.0 |
| ideal_3 | multilider | clasico | 30/30 | 50.200 | 32.800 | 62.6 | 0.0 | 19.0 |
| ideal_3 | multilider | hibrido | 30/30 | 85.600 | 32.800 | 121.4 | 9.0 | 25.0 |
| ideal_3 | leaderless | clasico | 30/30 | 0.000 | 75.200 | 105.2 | 0.0 | 30.0 |
| ideal_3 | leaderless | hibrido | 30/30 | 0.000 | 129.900 | 315.2 | 36.0 | 57.0 |
| perdidas_3_un_intento | lider_unico | clasico | 30/30 | 35.000 | 35.200 | 53.0 | 0.0 | 17.0 |
| perdidas_3_un_intento | lider_unico | hibrido | 15/30 | 529.650 | 35.200 | 55.2 | 5.0 | 12.0 |
| perdidas_3_un_intento | multilider | clasico | 30/30 | 50.200 | 32.800 | 62.6 | 0.0 | 19.0 |
| perdidas_3_un_intento | multilider | hibrido | 9/30 | 736.800 | 32.800 | 58.3 | 7.0 | 11.3 |
| perdidas_3_un_intento | leaderless | clasico | 30/30 | 0.000 | 75.200 | 105.2 | 0.0 | 30.0 |
| perdidas_3_un_intento | leaderless | hibrido | 4/30 | 0.000 | 129.100 | 149.2 | 23.0 | 27.6 |

## Rondas separadas y amortización (sin pérdidas)

Estas filas corresponden al escenario ideal_10. La fracción amortizada es contabilidad del arranque, no una ronda física fraccionaria.

| Mecanismo | Variante | Rondas de arranque | Rondas por escritura exitosa | Arranque amortizado µs/escritura |
|---|---|---:|---:|---:|

La confirmación acredita almacenamiento histórico, no permanencia como valor visible. Quórums intersectantes no implican consenso ni convergencia global sin reparación.

Esta es una validación funcional y exploratoria con semillas reproducibles, no una demostración de ventaja cuántica ni una campaña estadística definitiva.
