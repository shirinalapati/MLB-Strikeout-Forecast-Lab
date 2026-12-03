import { useEffect } from "react";
import { useData } from "./data";
import { useRoute } from "./router";
import { Footer, Header, Loading } from "./components/ui";
import Overview from "./views/Overview";
import Accuracy from "./views/Accuracy";
import AccuracyPitcher from "./views/AccuracyPitcher";
import Forecasts from "./views/Forecasts";
import ForecastPitcher from "./views/ForecastPitcher";
import Methods from "./views/Methods";
import { Notes, Present, PrintSlides } from "./views/Present";

export default function App() {
  const route = useRoute();
  const { data, error } = useData();
  const [page, arg] = route;

  useEffect(() => {
    if (page !== "present") window.scrollTo(0, 0);
  }, [page, arg]);

  if (error) {
    return (
      <div className="wrap view">
        <h1>Could not load the forecast data</h1>
        <p>{error}</p>
        <p>
          If you opened the file directly from disk, serve the built site instead: from <code>web/</code>, run <code>npm run demo</code>.
        </p>
      </div>
    );
  }
  if (page === "present") return data ? <Present data={data} n={Number(arg ?? 1)} /> : <Loading />;
  if (page === "print-slides") return data ? <PrintSlides data={data} /> : <Loading />;

  let body: React.ReactNode = <Loading />;
  if (data) {
    if (!page) body = <Overview data={data} />;
    else if (page === "accuracy") body = arg ? <AccuracyPitcher data={data} pid={arg} /> : <Accuracy data={data} />;
    else if (page === "forecasts") body = arg ? <ForecastPitcher data={data} pid={arg} /> : <Forecasts data={data} />;
    else if (page === "methods") body = <Methods data={data} />;
    else if (page === "notes") body = <Notes data={data} />;
    else
      body = (
        <div className="wrap view">
          <h1>Page not found</h1>
          <p>
            <a href="#/">Go to the overview</a>
          </p>
        </div>
      );
  }
  return (
    <>
      <Header route={route} meta={data?.meta ?? null} />
      <main id="main" tabIndex={-1}>
        {body}
      </main>
      <Footer meta={data?.meta ?? null} />
    </>
  );
}
