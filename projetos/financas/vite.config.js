export default {
    server: {host: "127.0.0.1", proxy: {"/api": "http://127.0.0.1:8000"}},
    build: {rollupOptions: {input: "painel.html"}}
};
