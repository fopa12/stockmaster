export default function ComingSoon({ title, step }) {
  return (
    <div>
      <h1 className="page-title">{title}</h1>
      <div className="card empty">Cet écran arrive à l'étape {step}.</div>
    </div>
  );
}
