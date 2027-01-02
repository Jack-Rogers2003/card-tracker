import { buildDemoCardSvg, demoCardDataUrl } from "./cardArt";
import { demoApi, demoRefreshSession, resetDemoState } from "./client";
import { DEMO_CARDS, DEMO_EMAIL } from "./seed";

describe("demo card art", () => {
  it("escapes XML special characters and returns a data URL", () => {
    const spec = {
      id: "en:test-1",
      name: "A & B <Card>",
      number: "1",
      setId: "test-set",
      language: "en",
      element: "storm" as const,
      rarity: "mythic" as const,
      power: 150,
    };
    const svg = buildDemoCardSvg(spec);
    expect(svg).toContain("A &amp; B &lt;Card&gt;");
    expect(svg).toContain("<svg ");
    expect(demoCardDataUrl(spec)).toMatch(/^data:image\/svg\+xml;charset=utf-8,/);
  });
});

describe("demoApi", () => {
  beforeEach(() => {
    window.localStorage.clear();
    resetDemoState();
  });

  it("starts signed in as the demo user and persists logout", async () => {
    expect((await demoRefreshSession()).email).toBe(DEMO_EMAIL);
    await demoApi.logout();
    await expect(demoRefreshSession()).rejects.toThrow("Demo session signed out");

    await demoApi.auth("login", "Collector@Example.com");
    expect((await demoRefreshSession()).email).toBe("collector@example.com");
  });

  it("filters cards by language, set, status, sort, and search query", async () => {
    const sets = await demoApi.listSets("en");
    expect(sets.map((s) => s.name)).toEqual(["Aether Dawn", "Emberfall", "Tidebreak"]);

    const english = await demoApi.listCards("en", null, 100, "");
    expect(english.items.length).toBe(DEMO_CARDS.filter((c) => c.language === "en").length);
    expect(english.next_cursor).toBeNull();

    const emberfall = await demoApi.listCards("en", null, 100, "", { setId: "emberfall" });
    expect(emberfall.items.length).toBe(12);
    expect(emberfall.items.every((c) => c.set_id === "emberfall")).toBe(true);

    const owned = await demoApi.listCards("en", null, 100, "", { status: "have", sort: "name" });
    expect(owned.items.length).toBeGreaterThan(0);
    const names = owned.items.map((c) => c.name);
    expect(names).toEqual([...names].sort((a, b) => a.localeCompare(b)));

    const search = await demoApi.listCards("en", null, 100, "sunspire");
    expect(search.items.map((c) => c.name)).toEqual(["Sunspire Stag"]);

    const japanese = await demoApi.listCards("ja", null, 100, "");
    expect(japanese.items.length).toBeGreaterThan(0);
    expect(japanese.items.every((c) => c.language === "ja")).toBe(true);
  });

  it("updates collection status, computes progress, and resets cleanly", async () => {
    const target = "en:aether-dawn-04";
    await demoApi.setStatus(target, "have");
    const owned = await demoApi.listCollectionCards("have");
    expect(owned.some((c) => c.id === target)).toBe(true);

    const progress = await demoApi.listCollectionProgress();
    const aether = progress.find((p) => p.language === "en" && p.set_id === "aether-dawn");
    expect(aether?.total).toBe(12);
    expect(aether?.have).toBe(5);

    resetDemoState();
    const restored = await demoApi.listCollection();
    expect(restored.some((e) => e.card_id === target)).toBe(false);
  });

  it("exports and imports collection entries in CSV and JSON", async () => {
    const csv = await demoApi.exportCollection("csv");
    expect(csv).toContain("card_id,status");
    expect(csv).toContain("en:aether-dawn-01,have");

    const json = await demoApi.exportCollection("json");
    const parsed = JSON.parse(json) as Array<{ card_id: string; status: string }>;
    expect(parsed.some((e) => e.card_id === "en:aether-dawn-01")).toBe(true);

    const res = await demoApi.importCollection([
      {
        card_id: "en:tidebreak-12",
        status: "want",
        quantity: 2,
        variant: "holo",
        condition: "mint",
        notes: "Trade binder",
      },
      { card_id: "en:unknown-99", status: "have" },
    ]);
    expect(res).toEqual({ imported: 1, skipped: 1 });
    const wanted = await demoApi.listCollectionCards("want");
    const imported = wanted.find((c) => c.id === "en:tidebreak-12");
    expect(imported).toMatchObject({
      quantity: 2,
      variant: "holo",
      condition: "mint",
      notes: "Trade binder",
    });
  });

  it("ignores stale or invalid collection entries loaded from localStorage", async () => {
    window.localStorage.setItem(
      "card-tracker:demo-state:v1",
      JSON.stringify({
        email: DEMO_EMAIL,
        signedIn: true,
        collection: {
          "en:aether-dawn-01": "have",
          "en:removed-card-99": "have",
          "en:aether-dawn-02": "invalid",
        },
      }),
    );

    vi.resetModules();
    const fresh = await import("./client");
    expect(await fresh.demoApi.listCollection()).toEqual([
      {
        card_id: "en:aether-dawn-01",
        status: "have",
        quantity: 1,
        variant: "normal",
        condition: "near_mint",
        notes: null,
      },
    ]);
  });
});
