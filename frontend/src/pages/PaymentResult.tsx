import {CheckCircle2, CircleX, Home} from 'lucide-react';
import {Link} from 'react-router-dom';

export default function PaymentResult({success}: {success: boolean}) {
  return <main className="payment-result-page"><section className={`payment-result-card ${success ? 'success' : 'failure'}`}>
    {success ? <CheckCircle2/> : <CircleX/>}
    <span>SMARTBIZ PAIEMENT</span>
    <h1>{success ? 'Paiement transmis' : 'Paiement non finalisé'}</h1>
    <p>{success ? 'Merci. La confirmation définitive sera enregistrée dès réception de la notification sécurisée du prestataire.' : 'Aucun paiement n’a été validé. Vous pouvez revenir dans la conversation et demander un nouveau lien.'}</p>
    <Link to="/"><Home/>Retour à SmartBiz</Link>
  </section></main>;
}
