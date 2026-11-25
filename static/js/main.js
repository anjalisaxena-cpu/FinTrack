function showPassword() {
    const passwordInput = document.getElementById("password");
    if (!passwordInput) {
        return;
    }
    passwordInput.type = passwordInput.type === "password" ? "text" : "password";
}
