# Evaluación del radar de cámaras (dispositivos simulados)

Generado el 2026-11-29 con el catálogo v1 (2026-11-29).

> **Esto es una simulación escrita por el implementador**, no la precisión sobre equipos reales: no hay equipos. Los prefijos MAC son reales (registro público del IEEE) y los puertos citan su fuente; los demás datos (scopes, banners, modelos) son simulados y los ítems `sintetico` lo declaran. La precisión sobre equipos reales **no está medida**: la guía `docs/resultados/prueba_manual_deteccion.md` queda lista para hacerlo.

33 dispositivos simulados de 10 marcas (Amcrest, Axis, Dahua, EZVIZ, Hanwha, Hikvision, Imou, Reolink, Tapo, Uniview). «Por confirmar» = el sistema dijo que no lo sabe (lo honesto); «erróneo» = dijo algo distinto de lo cierto (lo grave).

## Marca

| Escenario | Correctos | Por confirmar | Erróneos |
|---|---|---|---|
| sin_clave | 16/16 (100%) | 0 | 0 |
| con_clave | 11/11 (100%) | 0 | 0 |
| onvif_apagado | 5/6 (83%) | 1 | 0 |

## Modelo

| Escenario | Correctos | Por confirmar | Erróneos |
|---|---|---|---|
| sin_clave | 4/16 (25%) | 12 | 0 |
| con_clave | 11/11 (100%) | 0 | 0 |
| onvif_apagado | 0/6 (0%) | 6 | 0 |

## Categoria

| Escenario | Correctos | Por confirmar | Erróneos |
|---|---|---|---|
| sin_clave | 3/16 (19%) | 13 | 0 |
| con_clave | 10/11 (91%) | 0 | 1 |
| onvif_apagado | 0/6 (0%) | 6 | 0 |

**Marcas erróneas (nombrar una marca que no es): 0.**

### Errores

| Dispositivo | Campo | Esperado | Obtenido |
|---|---|---|---|
| dvr_8_canales_se_ve_como_nvr_sin_regla_de_modelo | categoria | dvr | nvr |

### Lo que el sistema declaró no saber

| Dispositivo | Campo | Esperado | Obtenido |
|---|---|---|---|
| hik_mac_y_puerto_8000 | modelo | DS-2CD2043G0-I | None |
| hik_mac_y_puerto_8000 | categoria | fija | desconocida |
| dahua_mac_y_puerto_37777 | modelo | IPC-HFW1230S | None |
| dahua_mac_y_puerto_37777 | categoria | fija | desconocida |
| tapo_mac_y_puerto_onvif_2020 | modelo | C210 | None |
| tapo_mac_y_puerto_onvif_2020 | categoria | ptz | desconocida |
| ezviz_solo_mac | modelo | C6N | None |
| ezviz_solo_mac | categoria | ptz | desconocida |
| reolink_solo_mac | modelo | RLC-510A | None |
| reolink_solo_mac | categoria | fija | desconocida |
| axis_solo_mac | modelo | M3045-V | None |
| axis_solo_mac | categoria | fija | desconocida |
| uniview_mac_con_onvif_que_pide_clave | modelo | IPC2122LR | None |
| uniview_mac_con_onvif_que_pide_clave | categoria | fija | camara |
| hanwha_solo_mac | modelo | XNP-6320H | None |
| hanwha_solo_mac | categoria | ptz | desconocida |
| amcrest_solo_mac | modelo | IP2M-841 | None |
| amcrest_solo_mac | categoria | fija | desconocida |
| imou_por_nombre_onvif | modelo | Ranger 2 | None |
| imou_por_nombre_onvif | categoria | ptz | camara |
| nvr_hikvision_por_tipo_onvif | modelo | DS-7608NI-K2 | None |
| camara_onvif_sin_clave_tipo_por_confirmar | modelo | IPC-HDW1230T1 | None |
| camara_onvif_sin_clave_tipo_por_confirmar | categoria | fija | camara |
| pistas_contradictorias_mac_hikvision_banner_dahua | categoria | desconocida | camara |
| modelo_hostil_con_html_y_control | categoria | fija | desconocida |
| hik_onvif_apagado | modelo | DS-2CD2143G0-I | None |
| hik_onvif_apagado | categoria | fija | desconocida |
| dahua_onvif_apagado | modelo | IPC-HDW1230T1 | None |
| dahua_onvif_apagado | categoria | fija | desconocida |
| tapo_onvif_apagado | modelo | C200 | None |
| tapo_onvif_apagado | categoria | ptz | desconocida |
| ezviz_onvif_apagado | modelo | C6N | None |
| ezviz_onvif_apagado | categoria | ptz | desconocida |
| imou_onvif_apagado_sin_ninguna_pista | marca | Imou | Desconocida |
| imou_onvif_apagado_sin_ninguna_pista | modelo | Ranger 2 | None |
| imou_onvif_apagado_sin_ninguna_pista | categoria | ptz | desconocida |
| reolink_onvif_apagado | modelo | RLC-510A | None |
| reolink_onvif_apagado | categoria | fija | desconocida |

## Pesos usados

`PESOS` = {'onvif_info': 3.0, 'modelo_regla': 2.5, 'scopes': 2.0, 'banner': 2.0, 'oui': 2.0, 'oui_generico': 1.0, 'puerto': 1.5}; `UMBRAL` = 2.0; `DIFERENCIA_MINIMA` = 1.0; `CONFIANZA_ALTA` = 4.5. Se eligieron antes de armar este conjunto y **no se ajustaron para que las cifras salieran bien** (ajustar pesos con un conjunto escrito por el mismo autor sería circular).

## Límites

- Sin clave, el modelo y el tipo exacto casi nunca se conocen: lo normal es «por confirmar».
- Sin reglas de modelo verificadas, un DVR no se distingue de un NVR.
- Las analógicas solo aparecen como canales de su DVR (se conocen con credenciales).
- Imou no tiene prefijo MAC propio en el registro del IEEE: sin ONVIF ni otra pista queda como Desconocida.
- Las cámaras de nube sin ONVIF no se ven en la red.
