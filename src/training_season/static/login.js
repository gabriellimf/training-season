import { apiGet, apiPost, requireApiFailure } from "./api.js";
import { TEXT } from "./constants.js";

const form = document.getElementById("login-form");
const password = document.getElementById("login-password");
const submit = document.getElementById("login-submit");
const errorText = document.getElementById("login-error");

function showFailure(failure) {
  requireApiFailure(failure);
  if (failure.kind === "network") errorText.textContent = TEXT.loginNoResponse;
  else if (failure.kind === "signed_out") errorText.textContent = TEXT.loginCookieRefused;
  else errorText.textContent = failure.message;
  password.select();
}

// Safari drops a Secure cookie on http://127.0.0.1, so the page checks the session first.
async function logIn(event) {
  event.preventDefault();
  errorText.textContent = "";
  submit.disabled = true;
  try {
    await apiPost("/api/login", { password: password.value });
    await apiGet("/api/state");
    location.replace("/");
  } catch (failure) {
    showFailure(failure);
  } finally {
    submit.disabled = false;
  }
}

form.addEventListener("submit", logIn);
