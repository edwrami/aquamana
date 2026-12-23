package co.aquamana.recolectores;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.provider.Settings;
import android.text.InputType;
import android.view.Gravity;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONObject;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Conductores y empleados de campo: ingreso con la clave que asignó el administrador en SIAA (se valida en el
 * servidor y define si transmite como camión o como empleado) e inicio/fin del envío de ubicación.
 */
public class PersonalActivity extends Activity {
    private final ExecutorService red = Executors.newSingleThreadExecutor();
    private final Handler ui = new Handler(Looper.getMainLooper());
    private TextView estado;
    private final BroadcastReceiver cambios = new BroadcastReceiver() {
        @Override public void onReceive(Context c, Intent i) { pintar(); }
    };

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        pintar();
    }

    @SuppressLint("UnspecifiedRegisterReceiverFlag")
    @Override
    protected void onResume() {
        super.onResume();
        IntentFilter f = new IntentFilter(ServicioUbicacion.ESTADO);
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(cambios, f, Context.RECEIVER_NOT_EXPORTED);
        else registerReceiver(cambios, f);
        validarSesion();
        pintar();
    }

    @Override
    protected void onPause() {
        super.onPause();
        try { unregisterReceiver(cambios); } catch (Exception ignored) { }
    }

    private LinearLayout base() {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setPadding(48, 64, 48, 48);
        l.setBackgroundColor(Color.WHITE);
        TextView t = new TextView(this);
        t.setText("Recolectores Aquamaná");
        t.setTextSize(22);
        t.setTextColor(Color.parseColor("#212529"));
        l.addView(t);
        return l;
    }

    private void mostrar(LinearLayout l) {
        ScrollView s = new ScrollView(this);
        s.addView(l);
        setContentView(s);
    }

    private TextView texto(String s, int tam) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(tam);
        t.setTextColor(Color.parseColor("#333333"));
        t.setPadding(0, 16, 0, 16);
        return t;
    }

    private Button boton(String s, String color) {
        Button b = new Button(this);
        b.setText(s);
        b.setAllCaps(false);
        b.setTextSize(17);
        b.setTextColor(Color.WHITE);
        b.setBackgroundColor(Color.parseColor(color));
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT);
        p.topMargin = 24;
        b.setLayoutParams(p);
        return b;
    }

    private void pintar() {
        if (Prefs.token(this).isEmpty() || !Prefs.esPersonal(this)) {  // el ingreso es la ventana única
            startActivity(new Intent(this, InicioActivity.class));
            finish();
            return;
        }
        pintarSesion();
    }

    private void pintarSesion() {
        LinearLayout l = base();
        String tipo = Prefs.de(this).getString("tipo", ""), placa = Prefs.de(this).getString("placa", "");
        l.addView(texto(Prefs.de(this).getString("nombre", ""), 20));
        l.addView(texto("CONDUCTOR".equals(tipo) ? "Conductor del camión " + placa
                : "Empleado de campo", 16));
        String motivo = Prefs.de(this).getString("motivo", "");
        if (!motivo.isEmpty()) {
            TextView aviso = texto("⚠ " + motivo, 15);
            aviso.setTextColor(Color.parseColor("#B02A37"));
            l.addView(aviso);
        }
        boolean activo = Prefs.transmitiendo(this);
        estado = texto(activo ? "✅ Transmitiendo cada " + Prefs.intervalo(this) + " segundos, aunque cierre la app."
                + (ServicioUbicacion.ultimoEnvio.isEmpty() ? "" : "\nÚltimo envío: " + ServicioUbicacion.ultimoEnvio)
                + (Cola.cantidad(this) > 1 ? "\nPuntos sin enviar (sin señal): " + Cola.cantidad(this) : "")
                : "⏹ El envío de ubicación está detenido.", 16);
        estado.setTextColor(Color.parseColor(activo ? "#146C43" : "#6C757D"));
        l.addView(estado);
        Button iniciar = boton(activo ? "Detener recorrido" : "Iniciar recorrido", activo ? "#B02A37" : "#198754");
        iniciar.setOnClickListener(v -> {
            if (Prefs.transmitiendo(this)) { ServicioUbicacion.detener(this); pintar(); }
            else pedirPermisosEIniciar();
        });
        iniciar.setEnabled(activo || motivo.isEmpty());
        l.addView(iniciar);
        l.addView(texto("Mientras transmite verá una notificación fija. Puede bloquear el celular o cerrar la app: el envío sigue. Si se reinicia el celular, abra la app y toque «Iniciar recorrido».", 13));
        Button app = boton("Ver mapa, facturas y PQRS", "#0B5394");
        app.setOnClickListener(v -> abrirApp());
        l.addView(app);
        Button salir = boton("Cerrar sesión", "#6C757D");
        salir.setOnClickListener(v -> new AlertDialog.Builder(this).setMessage("¿Cerrar sesión? Se detendrá el envío.")
                .setPositiveButton("Cerrar sesión", (d, w) -> cerrarSesion()).setNegativeButton("Cancelar", null).show());
        l.addView(salir);
        mostrar(l);
    }

    private void cerrarSesion() {
        String token = Prefs.token(this);
        ServicioUbicacion.detener(this);
        red.execute(() -> Api.llamar("POST", "/recoleccion/api/movil/salir/", token, new JSONObject()));
        Prefs.cerrarSesion(this);
        Cola.vaciar(this);
        pintar();
    }

    private com.google.androidbrowserhelper.trusted.TwaLauncher web;

    /** Lo mismo que un usuario normal: mapa, avisos, facturas, PQRS, horarios y publicaciones. */
    private void abrirApp() {
        String token = Prefs.token(this);
        red.execute(() -> {
            Api.Respuesta r = Api.llamar("GET", "/recoleccion/api/movil/estado/", token, null);
            ui.post(() -> {
                if (r.codigo == 200 && r.cuerpo != null) {
                    Prefs.sesion(this, token, r.cuerpo);
                    web = Web.abrir(this, r.cuerpo.optString("entrada", "/recoleccion/mapa/"), null);
                } else if (r.codigo == 401) {
                    validarSesion();
                } else {
                    web = Web.abrir(this, "/recoleccion/mapa/", null);
                }
            });
        });
    }

    @Override
    protected void onDestroy() {
        if (web != null) web.destroy();
        super.onDestroy();
    }

    private void validarSesion() {
        String token = Prefs.token(this);
        if (token.isEmpty()) return;
        red.execute(() -> {
            Api.Respuesta r = Api.llamar("GET", "/recoleccion/api/movil/estado/", token, null);
            if (r.codigo == 401) ui.post(() -> {
                ServicioUbicacion.detener(this);
                Prefs.cerrarSesion(this);
                Cola.vaciar(this);
                pintar();
                new AlertDialog.Builder(this).setMessage(r.error()).setPositiveButton("Aceptar", null).show();
            });
        });
    }

    private void pedirPermisosEIniciar() {
        if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.ACCESS_FINE_LOCATION,
                    Manifest.permission.ACCESS_COARSE_LOCATION}, 1);
            return;
        }
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 2);
            return;
        }
        pedirSinAhorroDeBateria();
        ServicioUbicacion.iniciar(this);
        pintar();
    }

    @SuppressLint("BatteryLife")
    private void pedirSinAhorroDeBateria() {
        // Algunos celulares (Xiaomi, Huawei, Samsung) cierran las apps en segundo plano para ahorrar batería
        PowerManager pm = (PowerManager) getSystemService(POWER_SERVICE);
        if (Build.VERSION.SDK_INT >= 23 && !pm.isIgnoringBatteryOptimizations(getPackageName())) {
            try {
                startActivity(new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
                        Uri.parse("package:" + getPackageName())));
            } catch (Exception ignored) { }
        }
    }

    @Override
    public void onRequestPermissionsResult(int codigo, String[] permisos, int[] resultados) {
        super.onRequestPermissionsResult(codigo, permisos, resultados);
        boolean ok = resultados.length > 0 && resultados[0] == PackageManager.PERMISSION_GRANTED;
        if (codigo == 1 && !ok) {
            new AlertDialog.Builder(this).setMessage("Sin el permiso de ubicación no se puede enviar el recorrido. "
                    + "Actívelo en Ajustes → Apps → Recolectores Aquamaná → Permisos.").setPositiveButton("Aceptar", null).show();
            return;
        }
        pedirPermisosEIniciar();  // sigue con el siguiente permiso (el de notificaciones es opcional)
    }
}
