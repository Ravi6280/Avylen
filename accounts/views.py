
from django.shortcuts import render, redirect
from django.contrib.auth import login
from django.views.decorators.cache import never_cache
from django.contrib.auth.decorators import login_required
from .forms import RegisterForm


def register(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        form = RegisterForm(request.POST)

        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect("home")
    else:
        form = RegisterForm()

    return render(request, "accounts/register.html", {
        "form": form
    })


@never_cache
@login_required
def profile(request):
    return render(request, "accounts/profile.html")
