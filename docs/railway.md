# Publicar SIAA en Railway (modo solo nube)

En Railway SIAA trabaja directamente sobre Supabase: los despliegues no borran información. Variables que hay que
configurar en el servicio (Railway → Variables):

| Variable | Valor |
|---|---|
| `DATABASE_URL` | Conexión de Supabase **Session pooler** (Supabase → botón *Connect* → *Session pooler*): `postgresql://postgres.<proyecto>:<contraseña>@aws-0-<región>.pooler.supabase.com:5432/postgres?sslmode=require`. No use la dirección `db.<proyecto>.supabase.co`: solo funciona por IPv6 y Railway normalmente no la alcanza. |
| `SIAA_MODO` | `nube` |
| `DJANGO_SECRET_KEY` | Texto aleatorio largo (no reutilice el del servidor de la oficina) |
| `SIAA_CONFIGURADO` | `1` |
| `NEXT_PUBLIC_SUPABASE_URL` | `https://<proyecto>.supabase.co` |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Clave publishable |
| `SUPABASE_SERVICE_KEY` | Clave secreta (fotos y documentos) |
| `SUPABASE_BUCKET` | `aquamana` |

`DJANGO_DEBUG` queda apagado por defecto en Railway. Si en la nube y en la oficina se trabaja a la vez, use en el
servidor de la oficina el modo «Servidor local y nube»: las dos bases se mantienen idénticas sin duplicar
números. Los respaldos programados los hace el servidor de la oficina.
