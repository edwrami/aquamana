from django import forms
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import transaction

from core.forms import BaseForm, BaseModelForm
from pqr.models import PQR

from .models import Novedad, PerfilRecoleccion, RutaRecoleccion, Vehiculo

User = get_user_model()


class IngresoForm(BaseForm):
    documento = forms.CharField(label="Número de documento", max_length=150,
                                widget=forms.TextInput(attrs={"autocomplete": "username", "inputmode": "numeric"}))
    password = forms.CharField(label="Contraseña", widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))

    def __init__(self, request=None, *a, **k):
        self.request, self.usuario = request, None
        super().__init__(*a, **k)

    def clean(self):
        d = super().clean()
        if d.get("documento") and d.get("password"):
            self.usuario = authenticate(self.request, username=d["documento"].strip(), password=d["password"])
            if self.usuario is None or not self.usuario.is_active:
                raise forms.ValidationError("Documento o contraseña incorrectos.")
        return d


class _DatosPersona(BaseForm):
    documento = forms.RegexField(label="Número de documento", regex=r"^[0-9A-Za-z.-]{4,20}$", max_length=20,
                                 error_messages={"invalid": "Escriba solo el número de documento."})
    first_name = forms.CharField(label="Nombres", max_length=150)
    last_name = forms.CharField(label="Apellidos", max_length=150)
    direccion = forms.CharField(label="Dirección", max_length=255)
    barrio = forms.CharField(max_length=100)
    municipio = forms.CharField(max_length=100)
    telefono = forms.CharField(label="Teléfono", max_length=20)

    def clean_documento(self):
        doc = self.cleaned_data["documento"].strip()
        actual = getattr(self, "perfil", None)
        otro = PerfilRecoleccion.objects.filter(documento=doc).exclude(pk=actual.pk if actual else None).first()
        if otro and otro.tipo in ("CONDUCTOR", "EMPLEADO") and not actual:
            raise forms.ValidationError(
                f"Usted ya está registrado como {otro.get_tipo_display().lower()} de la empresa. No necesita "
                "registrarse: ingrese con su documento y la clave que le dio la empresa.")
        if otro or User.objects.filter(username=doc).exclude(pk=actual.usuario_id if actual else None).exists():
            raise forms.ValidationError("Ya hay una cuenta con ese documento. Ingrese con su clave; si la olvidó, "
                                        "comuníquese con la empresa.")
        return doc


class RegistroForm(_DatosPersona):
    password1 = forms.CharField(label="Contraseña", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    password2 = forms.CharField(label="Repita la contraseña", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    def clean(self):
        d = super().clean()
        if d.get("password1") and d.get("password1") != d.get("password2"):
            self.add_error("password2", "Las contraseñas no coinciden.")
        elif d.get("password1"):
            try:
                validate_password(d["password1"], User(username=d.get("documento", ""),
                                                       first_name=d.get("first_name", "")))
            except forms.ValidationError as e:
                self.add_error("password1", e)
        return d

    @transaction.atomic
    def save(self, tipo="CIUDADANO", **extra):
        d = self.cleaned_data
        u = User.objects.create_user(username=d["documento"], password=d["password1"], first_name=d["first_name"],
                                     last_name=d["last_name"])
        return PerfilRecoleccion.objects.create(usuario=u, tipo=tipo, documento=d["documento"],
                                                direccion=d["direccion"], barrio=d["barrio"],
                                                municipio=d["municipio"], telefono=d["telefono"], **extra)


class PerfilAdminForm(BaseModelForm):
    """El administrador crea o edita ciudadanos, conductores y empleados de campo (con su contraseña)."""

    documento = forms.CharField(label="Número de documento", max_length=20)
    first_name = forms.CharField(label="Nombres", max_length=150)
    last_name = forms.CharField(label="Apellidos", max_length=150)
    password = forms.CharField(label="Contraseña", required=False, widget=forms.PasswordInput(render_value=False),
                               help_text="Obligatoria al crear. Al editar, déjela vacía para no cambiarla.")
    activo = forms.BooleanField(label="Puede ingresar", required=False, initial=True)
    cuentas = forms.CharField(label="Cuentas de servicios vinculadas", required=False,
                              help_text="Códigos de cuenta separados por coma. El usuario ve en la app sus facturas, "
                                        "consumos y pagos. También puede vincularlas él mismo desde la app.")

    class Meta:
        model = PerfilRecoleccion
        fields = ["tipo", "documento", "first_name", "last_name", "direccion", "barrio", "municipio", "telefono",
                  "cargo", "empleado", "fecha_contratacion", "rastrear"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.perfil = self.instance if self.instance.pk else None
        if self.perfil:
            u = self.perfil.usuario
            self.fields["first_name"].initial, self.fields["last_name"].initial = u.first_name, u.last_name
            self.fields["activo"].initial = u.is_active
            self.fields["cuentas"].initial = ", ".join(self.perfil.suscriptores.values_list("codigo", flat=True))
        self.order_fields(["tipo", "documento", "first_name", "last_name", "password", "activo", "cuentas"])

    clean_documento = _DatosPersona.clean_documento

    def clean_password(self):
        p = self.cleaned_data.get("password")
        if not self.perfil and not p:
            raise forms.ValidationError("Escriba la contraseña inicial.")
        if p:
            validate_password(p)
        return p

    def clean_cuentas(self):
        from suscriptores.models import Suscriptor
        codigos = [c.strip() for c in (self.cleaned_data.get("cuentas") or "").replace(";", ",").split(",") if c.strip()]
        encontrados = list(Suscriptor.objects.filter(codigo__in=codigos))
        faltan = set(codigos) - {s.codigo for s in encontrados}
        if faltan:
            raise forms.ValidationError(f"No existen estas cuentas: {', '.join(sorted(faltan))}.")
        return encontrados

    @transaction.atomic
    def save(self, commit=True):
        d = self.cleaned_data
        perfil = super().save(commit=False)
        u = perfil.usuario if perfil.pk else User(username=d["documento"])
        u.username, u.first_name, u.last_name, u.is_active = d["documento"], d["first_name"], d["last_name"], d["activo"]
        if d.get("password"):
            u.set_password(d["password"])
        u.save()
        if perfil.pk and (d.get("password") or not u.is_active):  # clave nueva o bloqueado: cierra sus celulares
            u.tokens_movil.filter(activo=True).update(activo=False)
        perfil.usuario = u
        perfil.save()
        perfil.suscriptores.set(d.get("cuentas") or [])
        return perfil


class VehiculoForm(BaseModelForm):
    class Meta:
        model = Vehiculo
        fields = ["placa", "marca", "modelo", "capacidad", "conductor", "activo"]

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.fields["conductor"].queryset = User.objects.filter(recoleccion__tipo="CONDUCTOR", is_active=True)
        self.fields["conductor"].label_from_instance = lambda u: f"{u.recoleccion.documento} - {u.get_full_name()}"
        self.fields["conductor"].help_text = "Créelo antes en Recolección → Usuarios, con tipo «Conductor»."

    def clean_placa(self):
        return self.cleaned_data["placa"].strip().upper()


class NovedadForm(BaseModelForm):
    class Meta:
        model = Novedad
        fields = ["titulo", "mensaje", "imagen", "imagen_url", "activo", "notificar"]



class VincularCuentaForm(BaseForm):
    """El usuario vincula su cuenta de servicios con el código de la factura y el documento del titular."""

    codigo = forms.CharField(label="Código de cuenta (aparece en su factura)", max_length=20)
    documento = forms.CharField(label="Número de documento del titular de la cuenta", max_length=30)

    def __init__(self, perfil, *a, **k):
        self.perfil, self.suscriptor = perfil, None
        super().__init__(*a, **k)

    def clean(self):
        from suscriptores.models import Suscriptor
        d = super().clean()
        if d.get("codigo") and d.get("documento"):
            s = Suscriptor.objects.filter(codigo__iexact=d["codigo"].strip()).first()
            limpio = lambda t: "".join(ch for ch in (t or "") if ch.isalnum()).upper()  # noqa: E731
            if not s or limpio(s.numero_documento) != limpio(d["documento"]):
                raise forms.ValidationError("El código de cuenta y el documento del titular no coinciden.")
            if self.perfil.suscriptores.filter(pk=s.pk).exists():
                raise forms.ValidationError("Esa cuenta ya está vinculada.")
            self.suscriptor = s
        return d


class PQRAppForm(BaseForm):
    tipo = forms.ChoiceField(label="Tipo de solicitud", choices=PQR.TIPOS)
    causal = forms.ChoiceField(label="Motivo", choices=PQR.CAUSALES, initial="OTRO")
    suscriptor = forms.ModelChoiceField(label="Cuenta de servicios", queryset=None, required=False,
                                        empty_label="(No es sobre una cuenta)")
    factura = forms.ModelChoiceField(label="Factura que reclama (opcional)", queryset=None, required=False)
    descripcion = forms.CharField(label="Describa su solicitud", widget=forms.Textarea(attrs={"rows": 5}),
                                  max_length=5000)
    telefono = forms.CharField(label="Teléfono de contacto", max_length=50, required=False)
    email = forms.EmailField(label="Correo para la respuesta (opcional)", required=False)
    direccion = forms.CharField(label="Dirección de notificación", max_length=200, required=False)
    adjunto = forms.FileField(label="Foto o documento (opcional)", required=False)

    def __init__(self, perfil, *a, **k):
        from facturacion.models import Factura
        super().__init__(*a, **k)
        cuentas = perfil.suscriptores.all()
        self.fields["suscriptor"].queryset = cuentas
        self.fields["suscriptor"].label_from_instance = lambda s: f"{s.codigo} - {s.direccion}"
        recientes = list(Factura.objects.filter(suscriptor__in=cuentas).exclude(estado="ANULADA")
                         .order_by("-fecha_emision").values_list("pk", flat=True)[:24])
        self.fields["factura"].queryset = Factura.objects.filter(pk__in=recientes).select_related(
            "periodo").order_by("-fecha_emision")
        self.fields["factura"].label_from_instance = lambda f: f"{f.numero} · {f.periodo.nombre}"
        if not cuentas:
            del self.fields["suscriptor"], self.fields["factura"]

    def clean_adjunto(self):
        a = self.cleaned_data.get("adjunto")
        if a:
            if a.size > 8 * 1024 * 1024:
                raise forms.ValidationError("El archivo no puede pasar de 8 MB.")
            if not a.name.lower().rsplit(".", 1)[-1] in ("jpg", "jpeg", "png", "pdf", "webp", "heic"):
                raise forms.ValidationError("Adjunte una foto (JPG, PNG) o un PDF.")
        return a

    def clean(self):
        d = super().clean()
        f, s = d.get("factura"), d.get("suscriptor")
        if f and s and f.suscriptor_id != s.pk:
            self.add_error("factura", "Esa factura no es de la cuenta escogida.")
        if f and not s:
            d["suscriptor"] = f.suscriptor
        return d


class RutaRecoleccionForm(BaseModelForm):
    class Meta:
        model = RutaRecoleccion
        fields = ["nombre", "residuo", "vehiculo", "barrios", "sectores", "lunes", "martes", "miercoles", "jueves",
                  "viernes", "sabado", "domingo", "hora_inicio", "hora_fin", "indicaciones", "activa"]
        widgets = {"hora_inicio": forms.TimeInput(attrs={"type": "time"}), "hora_fin": forms.TimeInput(attrs={"type": "time"}),
                   "barrios": forms.SelectMultiple(attrs={"size": 10})}

    def clean(self):
        d = super().clean()
        if not any(d.get(c) for c, _ in RutaRecoleccion.DIAS):
            raise forms.ValidationError("Marque al menos un día de recolección.")
        if d.get("hora_inicio") and d.get("hora_fin") and d["hora_fin"] <= d["hora_inicio"]:
            self.add_error("hora_fin", "Debe ser posterior a la hora de inicio.")
        return d
