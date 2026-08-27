/**
 * Runtime config, fetched once at startup from /config.json (deployed
 * alongside the static build, see public/config.sample.json). This is what
 * lets one build get deployed to dev/staging/prod with different API
 * endpoints without a rebuild - the deploy-time "parameters" the app needs
 * live here, not in a .env baked into the bundle.
 */

export interface RuntimeConfig {
  apiBaseUrl: string;
  apiKey: string;
  environmentLabel?: string;
}

let cached: RuntimeConfig | null = null;
let loading: Promise<RuntimeConfig> | null = null;

export function loadRuntimeConfig(): Promise<RuntimeConfig> {
  if (cached) return Promise.resolve(cached);
  if (loading) return loading;

  loading = fetch("./config.json", { cache: "no-store" })
    .then((res) => {
      if (!res.ok) {
        throw new Error(
          `Could not load config.json (${res.status}). Copy public/config.sample.json to public/config.json ` +
            `for local dev, or make sure it was deployed alongside index.html.`
        );
      }
      return res.json();
    })
    .then((json: RuntimeConfig) => {
      if (!json.apiBaseUrl) {
        throw new Error("config.json is missing required field: apiBaseUrl");
      }
      cached = json;
      return json;
    });

  return loading;
}
