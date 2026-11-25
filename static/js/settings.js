const darkModeButton =
    document.getElementById("darkModeButton");

const lightModeButton =
    document.getElementById("lightModeButton");


function applyTheme(theme) {

    if (theme === "light") {

        document.body.classList.add("light-mode");

    } else {

        document.body.classList.remove("light-mode");

    }

}


const savedTheme =
    localStorage.getItem("fintrack-theme") || "dark";

applyTheme(savedTheme);


if (darkModeButton) {

    darkModeButton.addEventListener(
        "click",
        function () {

            localStorage.setItem(
                "fintrack-theme",
                "dark"
            );

            applyTheme("dark");

        }
    );

}


if (lightModeButton) {

    lightModeButton.addEventListener(
        "click",
        function () {

            localStorage.setItem(
                "fintrack-theme",
                "light"
            );

            applyTheme("light");

        }
    );

}