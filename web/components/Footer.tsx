export default function Footer() {
  return (
    <footer className="footer">
      <div className="wrap footer-inner">
        <div className="logo-card big">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/galgotias_logo.jpg" alt="Galgotias University" />
        </div>
        <div className="footer-text">
          <div className="footer-title">When Deleted Vectors Come Back: Contract-Aware Stateful Testing of Vector Databases</div>
          <div>
            <b>Gaurang Pant</b> and <b>Shreya Singh</b> · guided by <b>Dr. Deepak</b>
          </div>
          <div className="muted">Galgotias University, School of Computer Science and Engineering</div>
          <div className="mono small muted" style={{ marginTop: 10 }}>
            VecContract · B.Tech capstone 2026-27 · this page runs entirely offline from scripts/dashboard.py
          </div>
        </div>
      </div>
    </footer>
  );
}
