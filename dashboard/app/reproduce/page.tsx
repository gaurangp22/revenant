import { H2 } from "@/components/Fig";
import { Runner } from "@/components/Runner";

export default function Reproduce() {
  return (
    <>
      <div className="kicker">§5 · Artifact</div>
      <h1>Run the reproducers</h1>
      <p className="lede">
        Each defect ships as a standalone Python script with no dependency on the tester. Running one here starts it on this machine with the project&apos;s virtual environment and streams its output.
      </p>
      <Runner />
      <H2 sec="5.1">From the command line</H2>
      <p>
        The same scripts run outside the dashboard, e.g. <code>python reproducers/duckdb_vss_empty_index_double_compact.py 20</code>. Version ranges and cross-platform rates are in <code>reproducers/README.md</code>; the draft upstream issues are in <code>docs/upstream_reports/</code>.
      </p>
    </>
  );
}
