import { createTheme } from "@mui/material/styles";

const theme = createTheme({
    palette: {
        mode: "dark",

        background: {
            default: "#0b1220",
            paper: "#111827",
        },

        primary: {
            main: "#38bdf8",
        },

        secondary: {
            main: "#22c55e",
        },

        error: {
            main: "#ef4444",
        },
    },

    typography: {
        fontFamily: "Inter, Arial, sans-serif",
    },
});

export default theme;