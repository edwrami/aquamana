from django import forms


class EstiloBootstrapMixin:
    """Aplica clases de Bootstrap 5 a todos los campos del formulario."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            w = campo.widget
            if isinstance(w, forms.CheckboxInput):
                w.attrs.setdefault("class", "form-check-input")
            elif isinstance(w, (forms.Select, forms.SelectMultiple)):
                w.attrs.setdefault("class", "form-select")
            else:
                w.attrs.setdefault("class", "form-control")
            if isinstance(campo, forms.DateTimeField):
                w.input_type = "datetime-local"
                w.format = "%Y-%m-%dT%H:%M"
            elif isinstance(campo, forms.DateField):
                w.input_type = "date"
                w.format = "%Y-%m-%d"
            if isinstance(w, forms.Textarea):
                w.attrs.setdefault("rows", 3)


class BaseModelForm(EstiloBootstrapMixin, forms.ModelForm):
    pass


class BaseForm(EstiloBootstrapMixin, forms.Form):
    pass
