const dev = process.env.NODE_ENV === "development";
export default {
  devIndicators: false,
  experimental: { cpus: 2 },
  ...(dev
    ? {
        async rewrites() {
          return [
            {
              source: "/api/:path*",
              destination: "http://127.0.0.1:8000/api/:path*",
            },
          ];
        },
      }
    : { output: "export" }),
};
