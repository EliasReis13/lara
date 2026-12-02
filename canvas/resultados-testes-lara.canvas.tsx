import {
  BarChart,
  Card,
  CardBody,
  CardHeader,
  Divider,
  Grid,
  H1,
  H2,
  PieChart,
  Stack,
  Stat,
  Table,
  Text,
  useHostTheme,
} from "cursor/canvas";

/**
 * Snapshot embutido de outputs/metrics/metrics_data.json.
 * Fonte canônica: bill_ws/src/lara/canvas/ (versionado no git).
 * Após novos runs: ros2 run lara_nlp metrics_report → atualizar DATA abaixo
 * → ./scripts/sync_canvas_symlinks.sh (preview no Cursor).
 */
const DATA = {
  generated_at: "2026-09-17T12:58:02.905072+00:00",
  total_runs: 2,
  intent_counts: { BRING: 1, FIND: 1 } as Record<string, number>,
  ambiente: {
    LARA_PIPELINE_TRACE: "1",
    LARA_KB_VALIDATION: "true",
    LARA_WORKSPACE: "/bill/bill_ws/src/lara",
    LARA_MAX_NEW_TOKENS: "160",
    LARA_GPU_MEM_FRACTION: "0.90",
    hostname: "bill8-Dell-G15-5520",
  },
  latency_series: [
    {
      run_id: "demo0001",
      comando: "Go to the kitchen and bring a Coca-Cola…",
      inferencia_ms: 5810,
      pos_ms: 3,
      orquestracao_ms: 3,
      bt_s: 8.0,
      total_s: 13.82,
    },
    {
      run_id: "demo0002",
      comando: "Go to the kitchen and find Samuel",
      inferencia_ms: 5540,
      pos_ms: 2,
      orquestracao_ms: 2,
      bt_s: 3.5,
      total_s: 9.04,
    },
  ],
  gpu_series: [
    {
      run_id: "demo0001",
      util_peak_pct: 99,
      mem_peak_mib: 2959,
      mem_total_mib: 4096,
      power_peak_w: 79,
    },
    {
      run_id: "demo0002",
      util_peak_pct: 97,
      mem_peak_mib: 2900,
      mem_total_mib: 4096,
      power_peak_w: 75,
    },
  ],
  runs: [
    {
      run_id: "demo0001",
      comando:
        "Go to the kitchen and bring a Coca-Cola to Samuel in the bedroom.",
      intent: "BRING",
      schema_valido: true,
      bt_status: "SUCCESS",
      kb_warnings: [
        {
          field: "target_object",
          value: "Coca-Cola",
          kb_category: "objects",
        },
      ],
      tempos: {
        lat_inferencia_s: 5.81,
        lat_pos_s: 0.003,
        lat_orquestracao_s: 0.003,
        dur_bt_s: 8.0,
        total_s: 13.82,
      },
      divergencias: [
        {
          action: "GRASP",
          mc_outcome: "unsupported",
          detail: "ação não suportada no bill_ws ainda",
        },
        {
          action: "NAVIGATE",
          mc_outcome: "location_unresolved",
          detail: "alias target missing: home",
        },
      ],
      gpu: {
        util_peak_pct: 99,
        mem_peak_mib: 2959,
        mem_total_mib: 4096,
        power_peak_w: 79,
        samples: 2,
      },
    },
    {
      run_id: "demo0002",
      comando: "Go to the kitchen and find Samuel",
      intent: "FIND",
      schema_valido: true,
      bt_status: "SUCCESS",
      kb_warnings: [] as { field: string; value: string; kb_category: string }[],
      tempos: {
        lat_inferencia_s: 5.54,
        lat_pos_s: 0.002,
        lat_orquestracao_s: 0.002,
        dur_bt_s: 3.5,
        total_s: 9.04,
      },
      divergencias: [] as {
        action: string;
        mc_outcome: string;
        detail: string;
      }[],
      gpu: {
        util_peak_pct: 97,
        mem_peak_mib: 2900,
        mem_total_mib: 4096,
        power_peak_w: 75,
        samples: 2,
      },
    },
  ],
};

function fmtMs(s: number | null | undefined): string {
  if (s == null) return "—";
  return `${Math.round(s * 1000)}`;
}

function fmtS(s: number | null | undefined): string {
  if (s == null) return "—";
  return s.toFixed(2);
}

export default function ResultadosTestesLara() {
  const theme = useHostTheme();
  const withDiv = DATA.runs.filter((r) => r.divergencias.length > 0).length;
  const withWarn = DATA.runs.filter((r) => r.kb_warnings.length > 0).length;
  const avgInfer =
    DATA.latency_series.reduce((a, r) => a + r.inferencia_ms, 0) /
    DATA.latency_series.length;

  const intentSlices = Object.entries(DATA.intent_counts).map(
    ([label, value]) => ({ label, value }),
  );

  return (
    <Stack gap={24} style={{ padding: 24, maxWidth: 1100 }}>
      <Stack gap={6}>
        <H1>Métricas LARA por execução</H1>
        <Text tone="secondary" size="small">
          Fonte: metrics_collector → outputs/metrics · snapshot{" "}
          {DATA.generated_at.slice(0, 19)} UTC · {DATA.ambiente.hostname}
        </Text>
      </Stack>

      <Grid columns={4} gap={12}>
        <Stat value={String(DATA.total_runs)} label="Execuções" />
        <Stat
          value={`${Math.round(avgInfer)} ms`}
          label="Inferência média"
          tone="info"
        />
        <Stat
          value={`${withWarn}/${DATA.total_runs}`}
          label="Com warning KB"
          tone={withWarn ? "warning" : "success"}
        />
        <Stat
          value={`${withDiv}/${DATA.total_runs}`}
          label="Com divergência BT↔MC"
          tone={withDiv ? "danger" : "success"}
        />
      </Grid>

      <Card>
        <CardHeader>Ambiente / config</CardHeader>
        <CardBody>
          <Table
            headers={["Chave", "Valor"]}
            rows={Object.entries(DATA.ambiente).map(([k, v]) => [k, v])}
            striped
          />
        </CardBody>
      </Card>

      <Stack gap={10}>
        <H2>Latência por fase (ms / s)</H2>
        <Text tone="secondary" size="small">
          Inferência = B_LLM − A_receive · BT = duração stubs · eixos em ms
          (inferência) e s (BT)
        </Text>
        <BarChart
          categories={DATA.latency_series.map((r) => r.run_id)}
          series={[
            {
              name: "Inferência (ms)",
              data: DATA.latency_series.map((r) => r.inferencia_ms),
              tone: "info",
            },
            {
              name: "BT ×100 (ms equiv.)",
              data: DATA.latency_series.map((r) => r.bt_s * 100),
              tone: "neutral",
            },
          ]}
          height={220}
        />
        <Table
          headers={[
            "run",
            "comando",
            "inferência (ms)",
            "pós (ms)",
            "orq. (ms)",
            "BT (s)",
            "total (s)",
          ]}
          rows={DATA.runs.map((r) => [
            r.run_id,
            r.comando.length > 48 ? r.comando.slice(0, 48) + "…" : r.comando,
            fmtMs(r.tempos.lat_inferencia_s),
            fmtMs(r.tempos.lat_pos_s),
            fmtMs(r.tempos.lat_orquestracao_s),
            fmtS(r.tempos.dur_bt_s),
            fmtS(r.tempos.total_s),
          ])}
          columnAlign={[
            "left",
            "left",
            "right",
            "right",
            "right",
            "right",
            "right",
          ]}
          striped
        />
      </Stack>

      <Grid columns={2} gap={16}>
        <Stack gap={10}>
          <H2>Distribuição de intents</H2>
          <PieChart data={intentSlices} />
        </Stack>
        <Stack gap={10}>
          <H2>GPU / VRAM (pico)</H2>
          <Text tone="secondary" size="small">
            nvidia-smi (GPU inteira) · VRAM total {DATA.gpu_series[0]?.mem_total_mib}{" "}
            MiB
          </Text>
          <BarChart
            categories={DATA.gpu_series.map((r) => r.run_id)}
            series={[
              {
                name: "Util pico (%)",
                data: DATA.gpu_series.map((r) => r.util_peak_pct),
                tone: "warning",
              },
              {
                name: "VRAM pico (MiB / 40)",
                data: DATA.gpu_series.map((r) => r.mem_peak_mib / 40),
                tone: "info",
              },
            ]}
            height={200}
          />
        </Stack>
      </Grid>

      <Stack gap={10}>
        <H2>Intents e schema</H2>
        <Table
          headers={["run", "comando", "intent", "schema", "bt_status"]}
          rows={DATA.runs.map((r) => [
            r.run_id,
            r.comando.length > 40 ? r.comando.slice(0, 40) + "…" : r.comando,
            r.intent,
            r.schema_valido ? "ok" : "inválido",
            r.bt_status,
          ])}
          rowTone={DATA.runs.map((r) =>
            r.schema_valido ? ("success" as const) : ("danger" as const),
          )}
          striped
        />
      </Stack>

      <Stack gap={10}>
        <H2>Warnings KB</H2>
        <Table
          headers={["run", "campo", "valor", "categoria"]}
          rows={DATA.runs.flatMap((r) =>
            r.kb_warnings.length
              ? r.kb_warnings.map((w) => [
                  r.run_id,
                  w.field,
                  w.value,
                  w.kb_category,
                ])
              : [[r.run_id, "—", "—", "nenhum"]],
          )}
          rowTone={DATA.runs.flatMap((r) =>
            r.kb_warnings.length
              ? r.kb_warnings.map(() => "warning" as const)
              : ["success" as const],
          )}
          striped
        />
      </Stack>

      <Stack gap={10}>
        <H2>Divergência BT (stubs) vs mission_control</H2>
        <Text tone="secondary" size="small">
          BT marca SUCCESS em stubs mesmo quando o robô real rejeita a ação
        </Text>
        <Table
          headers={["run", "bt", "ação", "mc_outcome", "detalhe"]}
          rows={DATA.runs.flatMap((r) =>
            r.divergencias.length
              ? r.divergencias.map((d) => [
                  r.run_id,
                  r.bt_status,
                  d.action,
                  d.mc_outcome,
                  d.detail,
                ])
              : [[r.run_id, r.bt_status, "—", "—", "alinhado"]],
          )}
          rowTone={DATA.runs.flatMap((r) =>
            r.divergencias.length
              ? r.divergencias.map(() => "danger" as const)
              : ["success" as const],
          )}
          striped
        />
      </Stack>

      <Divider />
      <Text tone="tertiary" size="small" style={{ color: theme.text.tertiary }}>
        Para atualizar: ros2 launch bill_bringup lara.launch.py metrics:=1
        kb_validation:=true · depois reabra / recole o snapshot de
        outputs/metrics/metrics_data.json neste canvas.
      </Text>
    </Stack>
  );
}
