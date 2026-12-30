// Ordre de grandeur des requêtes Groq, mesuré sur nos traitements (synthèse de 36 articles : environ 50 requêtes
// au rédacteur et 20 au relecteur). Le quota déjà utilisé dans la journée n'est pas connu ici.
export const QUOTA_PER_DAY = 100;
export const MAX_SELECTION = 20; // articles d'une synthèse : au plus 20 fiches par traitement

export function estimateRequests(newFiches: number, synthesisOf: number) {
  const synthesis = synthesisOf >= 2;
  return {
    writer: newFiches + (synthesis ? 10 + synthesisOf : 0),
    critic: Math.ceil(newFiches * 1.5) + (synthesis ? 5 + Math.ceil(synthesisOf / 2) : 0),
  };
}
