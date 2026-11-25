const savedTheme = localStorage.getItem("fintrack-theme") || "dark";

if (savedTheme === "light") {
    document.body.classList.add("light-mode");
}
