from django import forms


class ChangePasswordForm(forms.Form):
    password = forms.CharField(label='Password', max_length=100)
    password_r = forms.CharField(label='Repeat password', max_length=100)

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        password_r = cleaned_data.get('password_r')
        if password and password_r and password != password_r:
            raise forms.ValidationError("The passwords do not match")
        return cleaned_data


class ChangeNameForm(forms.Form):
    name = forms.CharField(label='Name', max_length=100)


class UploadFileForm(forms.Form):
    file = forms.FileField()
    extract = forms.BooleanField(required=False)


class RunForm(forms.Form):
    project = forms.CharField(label='Project', max_length=100)
    payload = forms.CharField(label='Payload', max_length=4096)
