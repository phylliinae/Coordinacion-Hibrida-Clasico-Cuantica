# Validación de la v4 con entrelazamiento W

Latencia virtual en microsegundos, condicionada al éxito. Arranque se cobra aparte: selección y establecimiento de roles. Leaderless selecciona dentro de cada operación.

Mensajes y rondas son promedios por ejecución (lote). Las rondas sumadas del lote representan trabajo de comunicación, no la duración crítica del lote concurrente. operaciones.csv contiene las rondas de cada escritura, incluyendo su selección.

| Escenario | Mecanismo | Variante | Éxitos / operaciones | Arranque µs | Latencia µs | Mensajes clásicos | Subsistemas | Rondas acumuladas |
|---|---|---|---:|---:|---:|---:|---:|---:|
| ideal_1 | lider_unico | clasico | 10/10 | 35.000 | 31.600 | 33.0 | 0.0 | 9.0 |
| ideal_1 | lider_unico | hibrido | 10/10 | 52.700 | 31.600 | 70.0 | 5.0 | 12.0 |
| ideal_1 | multilider | clasico | 10/10 | 50.200 | 31.600 | 42.6 | 0.0 | 11.0 |
| ideal_1 | multilider | hibrido | 10/10 | 85.600 | 31.600 | 101.4 | 9.0 | 17.0 |
| ideal_1 | leaderless | clasico | 10/10 | 0.000 | 75.200 | 35.3 | 0.0 | 10.0 |
| ideal_1 | leaderless | hibrido | 10/10 | 0.000 | 128.300 | 105.0 | 12.0 | 19.0 |
| ideal_10 | lider_unico | clasico | 100/100 | 35.000 | 47.800 | 123.0 | 0.0 | 45.0 |
| ideal_10 | lider_unico | hibrido | 100/100 | 52.700 | 47.800 | 160.0 | 5.0 | 48.0 |
| ideal_10 | multilider | clasico | 100/100 | 50.200 | 41.880 | 132.6 | 0.0 | 47.0 |
| ideal_10 | multilider | hibrido | 100/100 | 85.600 | 41.880 | 191.4 | 9.0 | 53.0 |
| ideal_10 | leaderless | clasico | 100/100 | 0.000 | 76.800 | 355.7 | 0.0 | 100.0 |
| ideal_10 | leaderless | hibrido | 100/100 | 0.000 | 160.924 | 1047.8 | 120.0 | 190.0 |
| conflictos_10 | lider_unico | clasico | 100/100 | 35.000 | 47.800 | 123.0 | 0.0 | 45.0 |
| conflictos_10 | lider_unico | hibrido | 100/100 | 52.700 | 47.800 | 160.0 | 5.0 | 48.0 |
| conflictos_10 | multilider | clasico | 100/100 | 50.200 | 41.880 | 132.6 | 0.0 | 47.0 |
| conflictos_10 | multilider | hibrido | 100/100 | 85.600 | 41.880 | 191.4 | 9.0 | 53.0 |
| conflictos_10 | leaderless | clasico | 100/100 | 0.000 | 76.800 | 355.7 | 0.0 | 100.0 |
| conflictos_10 | leaderless | hibrido | 100/100 | 0.000 | 160.924 | 1047.8 | 120.0 | 190.0 |
| perdidas_3 | lider_unico | clasico | 30/30 | 35.000 | 35.200 | 53.0 | 0.0 | 17.0 |
| perdidas_3 | lider_unico | hibrido | 24/30 | 1043.480 | 35.200 | 92.0 | 9.0 | 19.2 |
| perdidas_3 | multilider | clasico | 30/30 | 50.200 | 32.800 | 62.6 | 0.0 | 19.0 |
| perdidas_3 | multilider | hibrido | 21/30 | 1665.150 | 32.800 | 116.7 | 14.2 | 23.1 |
| perdidas_3 | leaderless | clasico | 30/30 | 0.000 | 75.200 | 105.2 | 0.0 | 30.0 |
| perdidas_3 | leaderless | hibrido | 14/30 | 0.000 | 1558.129 | 298.7 | 52.8 | 56.7 |
| fallo_fuente | lider_unico | clasico | 10/10 | 35.000 | 31.600 | 33.0 | 0.0 | 9.0 |
| fallo_fuente | lider_unico | hibrido | 0/10 | 3006.600 | sin éxitos | 16.0 | 0.0 | 4.0 |
| fallo_fuente | multilider | clasico | 10/10 | 50.200 | 31.600 | 42.6 | 0.0 | 11.0 |
| fallo_fuente | multilider | hibrido | 0/10 | 3006.600 | sin éxitos | 16.0 | 0.0 | 4.0 |
| fallo_fuente | leaderless | clasico | 10/10 | 0.000 | 75.200 | 35.3 | 0.0 | 10.0 |
| fallo_fuente | leaderless | hibrido | 0/10 | 0.000 | sin éxitos | 17.0 | 0.0 | 5.0 |

## Rondas separadas y amortización (sin pérdidas)

Estas filas corresponden al escenario ideal_10. La fracción amortizada es contabilidad del arranque, no una ronda física fraccionaria.

| Mecanismo | Variante | Rondas de arranque | Rondas por escritura exitosa | Arranque amortizado µs/escritura |
|---|---|---:|---:|---:|
| lider_unico | clasico | 5.0 | 4.0 | 3.500 |
| lider_unico | hibrido | 8.0 | 4.0 | 5.270 |
| multilider | clasico | 7.0 | 4.0 | 5.020 |
| multilider | hibrido | 13.0 | 4.0 | 8.560 |
| leaderless | clasico | 0.0 | 10.0 | 0.000 |
| leaderless | hibrido | 0.0 | 19.0 | 0.000 |

La confirmación acredita almacenamiento histórico, no permanencia como valor visible. Quórums intersectantes no implican consenso ni convergencia global sin reparación.

Esta es una validación funcional y exploratoria con semillas reproducibles, no una demostración de ventaja cuántica ni una campaña estadística definitiva.
