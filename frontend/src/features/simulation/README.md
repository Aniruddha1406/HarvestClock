# Simulation integration

The existing Simulator route and dashboard action mount this feature. Requests use VITE_API_BASE_URL and explicit POST /simulate calls. Input changes abort pending work and clear results.

The request supports crop, farm, market, as_of, compare_day, and optional price, transportation, storage, weather-loss, and labour assumptions. Waiting days convert to compare_day using calendar date arithmetic. Values are converted from display INR to integer paise before POST.

The response supplies revenue, aggregate cost, net, explanation and source. Itemized costs, risk, feasibility, recommended strategy, other crop changes and resource schedules need backend response fields. Their unavailable state is explicit. Strategy selection currently changes the inspected strategy panel. No frontend ranking is calculated.

The farm service currently stores local farms and uses fixture markets. A server-side farm with matching IDs is required for a successful simulation. The API currently returns 501 until its optimizer adapter is registered.
