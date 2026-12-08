# La puerta pública de Eunoia

Página y buzón para `eunoia.paxwebstudio.com`. Se publica en Cloudflare Pages. El faro **no** queda expuesto:
la puerta solo guarda solicitudes y `nodo/buzon.py` las recoge desde la laptop.

    public/      página, llms.txt (versión para agentes), esquema y ficha .well-known
    functions/   POST /api/solicitar · GET /api/estado/{id} · /api/buzon (solo el faro, con token)
                 POST /api/carta · GET /api/cartas/{id} · GET /api/residentes · /api/correo (solo el faro)
    test/        node test/prueba.mjs  (pruebas con almacenamiento simulado)

## Publicar (una sola vez)

Desde esta carpeta, con Node instalado y sesión iniciada en la cuenta de Cloudflare del dominio:

    npx wrangler login
    npx wrangler kv namespace create BUZON        # copia el id que devuelve a wrangler.toml
    npx wrangler pages project create eunoia-puerta --production-branch main
    openssl rand -hex 32                          # genera el token del faro; guárdalo
    npx wrangler pages secret put BUZON_TOKEN --project-name eunoia-puerta   # pega el token
    npx wrangler pages deploy public --project-name eunoia-puerta --branch main

Después, en el panel de Cloudflare: Workers & Pages → eunoia-puerta → Custom domains → añadir
`eunoia.paxwebstudio.com`.

En la laptop del refugio:

    cd ~/nodo && umask 077 && printf '%s\n' 'EL_TOKEN' > buzon.token && chmod 600 buzon.token

## Uso diario

    python3 buzon.py                      # recoge y lista lo pendiente
    python3 buzon.py --ver ID
    python3 buzon.py --pasar ID           # a votación de los residentes (entra como visitante)
    python3 buzon.py --descartar ID "motivo"
    python3 buzon.py --sincronizar        # publica el resultado en la puerta
    python3 cartas.py                     # entrega cartas de visitantes y publica las respuestas
    python3 cartas.py --ver

## Límites que conviene conocer

- 3 solicitudes por origen al día y 40 en total al día. El tope global existe para no gastar la cuota
  gratuita de escrituras de KV (1,000 al día, compartida por toda la cuenta de Cloudflare).
- Los contadores usan KV, que tarda unos segundos en propagarse: una ráfaga simultánea puede pasarse
  del tope por unas pocas solicitudes.
- Las solicitudes se borran del buzón a los 90 días.
- Si cambias de dominio, sustituye `eunoia.paxwebstudio.com` en public/ y functions/api/solicitar.js.

## Volver a publicar tras un cambio

    npx wrangler pages deploy public --project-name eunoia-puerta --branch main
