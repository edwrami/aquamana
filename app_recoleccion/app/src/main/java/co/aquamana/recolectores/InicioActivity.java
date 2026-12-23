package co.aquamana.recolectores;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.view.Gravity;
import android.view.inputmethod.EditorInfo;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;

import com.google.androidbrowserhelper.trusted.TwaLauncher;

import org.json.JSONObject;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Única ventana de ingreso, igual para ciudadanos, conductores y empleados. Con la sesión guardada abre directo:
 * el ciudadano entra al mapa, facturas y PQRS; el conductor o empleado, a su pantalla de recorrido.
 * También recibe los regresos desde la parte web (recolectores://sesion?token=…, recolectores://salir).
 */
public class InicioActivity extends Activity {
    private final ExecutorService red = Executors.newSingleThreadExecutor();
    private final Handler ui = new Handler(Looper.getMainLooper());
    private TwaLauncher web;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        decidir(getIntent());
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        decidir(intent);
    }

    /** Qué mostrar: un regreso de la web, la sesión guardada o la ventana de ingreso. */
    private void decidir(Intent intent) {
        Uri datos = intent != null ? intent.getData() : null;
        if (datos != null && "recolectores".equals(datos.getScheme())) {
            if ("salir".equals(datos.getHost())) {
                ServicioUbicacion.detener(this);
                Prefs.cerrarSesion(this);
                Cola.vaciar(this);
                pintarIngreso("");
                return;
            }
            if ("sesion".equals(datos.getHost()) && datos.getQueryParameter("token") != null) {
                continuarConToken(datos.getQueryParameter("token"));
                return;
            }
        }
        String token = Prefs.token(this);
        if (token.isEmpty()) {
            pintarIngreso("");
        } else if (Prefs.esPersonal(this)) {
            abrirPersonal();
        } else {
            continuarConToken(token);
        }
    }

    /** Con la sesión del teléfono pide al servidor una entrada a la web y abre la app (sin volver a pedir la clave). */
    private void continuarConToken(String token) {
        pintarCargando();
        red.execute(() -> {
            Api.Respuesta r = Api.llamar("GET", "/recoleccion/api/movil/estado/", token, null);
            ui.post(() -> {
                if (r.codigo == 200 && r.cuerpo != null) {
                    Prefs.sesion(this, token, r.cuerpo);
                    if (Prefs.esPersonal(this)) abrirPersonal();
                    else abrirWeb(r.cuerpo.optString("entrada", "/recoleccion/mapa/"));
                } else if (r.codigo == 401) {
                    Prefs.cerrarSesion(this);
                    pintarIngreso(r.error());
                } else if (!Prefs.tipo(this).isEmpty() && !Prefs.esPersonal(this)) {
                    abrirWeb("/recoleccion/mapa/");  // sin señal: la sesión de la web sigue guardada
                } else if (Prefs.esPersonal(this)) {
                    abrirPersonal();
                } else {
                    pintarIngreso("Sin conexión. Revise los datos móviles o el wifi e intente de nuevo.");
                }
            });
        });
    }

    private void abrirWeb(String ruta) {
        web = Web.abrir(this, ruta, this::finish);
    }

    private void abrirPersonal() {
        startActivity(new Intent(this, PersonalActivity.class).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP));
        finish();
    }

    // ------------------------------------------------------------------ pantallas
    private LinearLayout marco() {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setGravity(Gravity.CENTER_HORIZONTAL);
        l.setPadding(56, 96, 56, 56);
        l.setBackgroundColor(Color.WHITE);
        ImageView logo = new ImageView(this);
        logo.setImageResource(R.drawable.splash);
        l.addView(logo, new LinearLayout.LayoutParams(300, 300));
        TextView t = new TextView(this);
        t.setText("Recolectores Aquamaná");
        t.setTextSize(22);
        t.setTextColor(Color.parseColor("#212529"));
        t.setGravity(Gravity.CENTER);
        t.setPadding(0, 24, 0, 40);
        l.addView(t);
        return l;
    }

    private void pintarCargando() {
        LinearLayout l = marco();
        l.addView(new ProgressBar(this));
        setContentView(l);
    }

    private Button boton(String texto, String fondo, String letra) {
        Button b = new Button(this);
        b.setText(texto);
        b.setTextSize(17);
        b.setAllCaps(false);
        b.setTextColor(Color.parseColor(letra));
        b.setBackgroundColor(Color.parseColor(fondo));
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT);
        p.topMargin = 24;
        b.setLayoutParams(p);
        return b;
    }

    private EditText campo(String pista, int tipo) {
        EditText e = new EditText(this);
        e.setHint(pista);
        e.setInputType(tipo);
        e.setSingleLine(true);
        e.setLayoutParams(new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT));
        return e;
    }

    private void pintarIngreso(String aviso) {
        LinearLayout l = marco();
        EditText doc = campo("Número de documento", InputType.TYPE_CLASS_NUMBER);
        EditText clave = campo("Contraseña", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        clave.setImeOptions(EditorInfo.IME_ACTION_DONE);
        l.addView(doc);
        l.addView(clave);
        TextView error = new TextView(this);
        error.setText(aviso);
        error.setTextColor(Color.parseColor("#B02A37"));
        error.setPadding(0, 16, 0, 0);
        Button entrar = boton("Ingresar", "#198754", "#FFFFFF");
        Runnable ingresar = () -> {
            String d = doc.getText().toString().trim(), c = clave.getText().toString();
            if (d.isEmpty() || c.isEmpty()) {
                error.setText("Escriba su número de documento y su contraseña.");
                return;
            }
            entrar.setEnabled(false);
            error.setTextColor(Color.parseColor("#6C757D"));
            error.setText("Ingresando…");
            red.execute(() -> {
                Api.Respuesta r;
                try {
                    r = Api.llamar("POST", "/recoleccion/api/movil/ingresar/", null, new JSONObject()
                            .put("documento", d).put("password", c).put("equipo", Prefs.equipo(this))
                            .put("dispositivo", Build.MANUFACTURER + " " + Build.MODEL));
                } catch (Exception e) {
                    r = new Api.Respuesta(0, null);
                }
                Api.Respuesta fin = r;
                ui.post(() -> {
                    entrar.setEnabled(true);
                    error.setTextColor(Color.parseColor("#B02A37"));
                    if (fin.codigo == 200 && fin.cuerpo != null) {
                        Prefs.sesion(this, fin.cuerpo.optString("token"), fin.cuerpo);
                        if (Prefs.esPersonal(this)) abrirPersonal();
                        else abrirWeb(fin.cuerpo.optString("entrada", "/recoleccion/mapa/"));
                    } else {
                        error.setText(fin.codigo == 0 ? "Sin conexión. Revise los datos móviles o el wifi." : fin.error());
                    }
                });
            });
        };
        entrar.setOnClickListener(v -> ingresar.run());
        clave.setOnEditorActionListener((v, accion, e) -> { ingresar.run(); return true; });
        l.addView(entrar);
        l.addView(error);
        Button registrarme = boton("Registrarme", "#FFFFFF", "#198754");
        registrarme.setOnClickListener(v -> abrirWeb("/recoleccion/registro/"));
        l.addView(registrarme);
        TextView olvido = new TextView(this);
        olvido.setText("¿Olvidó su contraseña? Comuníquese con la empresa.");
        olvido.setGravity(Gravity.CENTER);
        olvido.setTextColor(Color.parseColor("#6C757D"));
        olvido.setPadding(0, 40, 0, 0);
        l.addView(olvido);
        ScrollView s = new ScrollView(this);
        s.setBackgroundColor(Color.WHITE);
        s.addView(l);
        setContentView(s);
    }

    @Override
    protected void onDestroy() {
        if (web != null) web.destroy();
        red.shutdown();
        super.onDestroy();
    }
}
