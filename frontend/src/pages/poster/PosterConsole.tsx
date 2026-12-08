import Stub from "../../components/Stub";

// EXTENSION POINT: poster console (rubric, blind ranking, decisions). Use `api` from lib/api.ts;
// add the poster endpoints there (PUT /postings/{id}/rubric, POST .../rank, GET .../ranking, POST .../decision).
export default function PosterConsole() {
  return (
    <Stub
      title="Poster console"
      lead="Set the rubric, rank applicants blind, and make every decision yourself."
      endpoints={["PUT /postings/{id}/rubric", "POST /postings/{id}/rank", "GET /postings/{id}/ranking", "POST /postings/{id}/candidates/{alias}/decision"]}
    />
  );
}
