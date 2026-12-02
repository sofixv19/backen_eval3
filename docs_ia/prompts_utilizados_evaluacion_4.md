# Uso de IA — Evaluación Sumativa 4 (API RESTful)

Herramienta utilizada: **Claude** (Anthropic), en modo Cowork. Este documento
resume los prompts utilizados, las respuestas obtenidas y cómo se aplicaron,
con énfasis en las **recomendaciones de seguridad** que pide la pauta
(punto 3, "Implementación de Seguridad Basada en IA").

## 1. Análisis de la pauta y elección de recursos

**Prompt utilizado:** se adjuntó la pauta de la Evaluación 4
(`Eva_Sumativa_4.pdf`) indicando "la última prueba de backend", y se entregó
el proyecto de la Evaluación 3.

**Respuesta obtenida:** Claude resumió los requisitos (DRF, JWT con SimpleJWT,
Swagger/OpenAPI, 2 mantenedores + 1 transacción por API, datos sensibles por
perfil, despliegue en EC2) y propuso exponer **Funcionarios** y **Vecinos**
como mantenedores y **Solicitud vecinal** como transacción, porque:
- los dos mantenedores tienen datos personales reales (RUT, correo, teléfono,
  dirección), lo que permite demostrar con claridad la protección de datos
  sensibles;
- la solicitud vecinal relaciona ambos mantenedores (Vecino y Funcionario)
  más la Delegación, y representa un problema real de la municipalidad.

**Aplicación:** se eligió esa opción y se creó la app `api/`.

## 2. Configuración de Django REST Framework

**Prompt utilizado:** configurar DRF según la documentación oficial, con
serializers, endpoints RESTful y rutas.

**Respuesta obtenida / aplicación:**
- `rest_framework`, `drf_spectacular` y la lista negra de SimpleJWT en
  `INSTALLED_APPS`; bloque `REST_FRAMEWORK` en `settings.py`.
- `ModelViewSet` + `DefaultRouter` → rutas RESTful estándar
  (`GET/POST /recurso/`, `GET/PUT/PATCH/DELETE /recurso/{id}/`).
- Versionado de la API con el prefijo `/api/v1/`, para poder cambiarla en el
  futuro sin romper a los sistemas que ya la consumen.
- Paginación (10 por página), búsqueda (`?search=`) y orden (`?ordering=`).

## 3. Recomendaciones de seguridad obtenidas con IA y cómo se aplicaron

| Aspecto (pauta) | Recomendación de la IA | Aplicación en el código |
|---|---|---|
| Protección de endpoints | Denegar por defecto: que todo endpoint exija autenticación salvo los que se declaren públicos. | `DEFAULT_PERMISSION_CLASSES = IsAuthenticated`; solo el índice, el login y Swagger son públicos. |
| Protección de endpoints | Autenticar la API solo con JWT, separada de la sesión web, para no depender de cookies ni CSRF. | `DEFAULT_AUTHENTICATION_CLASSES = JWTAuthentication`. |
| Restricción de permisos | Reutilizar los permisos de Django de los grupos (no inventar otro sistema) y exigir también `view_` en los GET (DRF por defecto no lo hace). | `api/permisos.py` → `PermisosPorPerfil` (403 si falta el permiso). La acción "cerrar" exige `change_solicitudvecinal`. |
| Validación de datos | Validar en el servidor aunque el cliente valide: RUT con dígito verificador, unicidad comparando el RUT ya normalizado, largos mínimos, opciones válidas, y reglas de negocio entre entidades. | `api/serializers.py` (reusa `funcionarios/rut.py`). El funcionario debe estar activo y pertenecer a la delegación de la solicitud. `codigo`, `estado` y `registrada_por` son de solo lectura: el cliente no puede falsificarlos. |
| Manejo seguro de errores | Un formato JSON único para todos los errores y no exponer trazas ni detalles internos en los 500. | `api/errores.py`: `{"error", "codigo", "mensaje", "detalles"}`; los 500 se registran en el log del servidor y al cliente solo le llega un mensaje genérico. Rutas inexistentes bajo `/api/` → 404 JSON. |
| Manejo seguro de errores | Usar 409 Conflict para reglas de negocio (en vez de un 500 por `ProtectedError`). | Eliminar funcionario/vecino con solicitudes → 409; modificar o eliminar una solicitud cerrada → 409. |
| Configuración de JWT | Access de vida corta, refresh más largo, rotación del refresh con lista negra, clave de firma en variable de entorno y endpoint para cerrar sesión. | `SIMPLE_JWT`: access 15 min, refresh 24 h, `ROTATE_REFRESH_TOKENS` + `BLACKLIST_AFTER_ROTATION`, `JWT_SIGNING_KEY` desde `.env`, `/api/token/logout/`. |
| Configuración de JWT | No poner datos sensibles dentro del token (un JWT se puede decodificar sin la clave). | El token solo lleva `user_id`, `username` y `perfil`. |
| Protección frente a fuerza bruta | Limitar los intentos de login y la cantidad de peticiones. | Throttling: login 5/min (429), usuario 120/min, anónimo 30/min. |
| Protección de datos sensibles | Serializers diferenciados por perfil: los campos sensibles como `write_only` para el perfil Usuario (puede enviarlos al registrar, pero nunca se los devuelve). | `FuncionarioPublicoSerializer`, `VecinoPublicoSerializer`, `SolicitudPublicaSerializer`. El perfil Usuario ve un RUT parcial (`**.***.678-5`). |
| Protección de datos sensibles | Impedir que el perfil Usuario **busque** por campos que no puede ver (si no, podría adivinarlos). | `search_fields` cambia según el perfil. |
| Buenas prácticas | Respuestas siempre en JSON, códigos HTTP correctos, documentación con ejemplos y probar todo con pruebas automatizadas. | `JSONRenderer`/`JSONParser`; Swagger con ejemplos por perfil y respuestas 200/201/400/401/403/404/409/429. Suite de pruebas con 70+ verificaciones. |

## 4. Documentación con Swagger/OpenAPI

**Prompt utilizado:** documentar los endpoints con parámetros, respuestas,
ejemplos JSON y autenticación JWT, y poder probarlos con *Authorize*.

**Respuesta obtenida / aplicación:** se usó **drf-spectacular** (genera
OpenAPI 3) con `drf-spectacular-sidecar` para servir los archivos de Swagger UI
desde el propio servidor (sin depender de un CDN externo). Cada endpoint tiene
resumen, descripción, parámetros de filtro, ejemplos de petición y de respuesta
(uno para Administrador y otro para perfil Usuario) y los códigos de error
posibles. El esquema se valida con `python manage.py spectacular --validate`.

## 5. Verificación

**Prompt utilizado:** comprobar que todo funcione antes de entregar.

**Respuesta obtenida / aplicación:** Claude escribió y ejecutó una suite de
pruebas (`APIClient` de DRF) que recorre login, refresh, lista negra, token
expirado y alterado, límite de intentos, permisos de los 3 perfiles, ocultamiento
de datos sensibles, CRUD completo de los 2 mantenedores, la transacción de punta
a punta (crear, modificar, cerrar, eliminar) y los formatos de error. Durante las
pruebas se detectó que un RUT de ejemplo de la documentación tenía el dígito
verificador incorrecto y que, con `DEBUG=True`, una ruta inexistente de la API
devolvía la página HTML de Django; ambos se corrigieron (ejemplos con RUT válido
y ruta "atrapa-todo" que responde 404 en JSON).

## 6. Sección Elías — Delegaciones, Categorías y Registrar actividad

Herramienta utilizada: **GitHub Copilot**.

**Prompts utilizados (resumen fiel):**

- Se indicó que la API existente era la de Sofía, y se asignó a Elías
  **Delegaciones** y **Categorías** junto con la transacción **Registrar
  actividad**.
- Se confirmó que solo debía implementarse la parte de Elías.
- Se pidió agregar esta documentación como una sección por integrante en el
  documento compartido de la Evaluación 4 y describir la integración por
  GitHub en `main` (no desde la etiqueta `eval3` ni copiando código
  manualmente en EC2). Después de integrar, el usuario ejecutará `git pull` y
  reiniciará el servidor de la instancia existente.

**Respuesta obtenida / decisiones aplicadas:** se acordó limitar esta sección
al trabajo de Elías, conservar las APIs ya integradas y seguir los patrones de
DRF, JWT, permisos por perfil, validación y Swagger/OpenAPI definidos para la
Evaluación 4. La documentación se agrega aquí como una sección por integrante
para evitar archivos duplicados con el mismo propósito.

**Aplicación:** se exponen las rutas `/api/v1/delegaciones/`,
`/api/v1/categorias/` y `/api/v1/actividades/`. Delegaciones conserva una
respuesta de catálogo sin datos de contacto para perfiles no administradores;
la transacción relaciona la delegación y categoría seleccionadas y normaliza
el código de actividad. Se verificó con `python manage.py test api` (3 pruebas
aprobadas), `python manage.py check` y `python manage.py spectacular
--validate` (sin errores ni advertencias). La sincronización con EC2 se hará
después de integrar los cambios en `main`; no se ejecutaron comandos en el
servidor.
