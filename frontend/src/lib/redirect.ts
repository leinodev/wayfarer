/** Leave the app for another site (Stripe Checkout and the billing portal). */
export function redirectTo(url: string) {
  window.location.assign(url)
}
