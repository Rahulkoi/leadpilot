const FORECAST_LABEL = {
  sunny: 'Sunny',
  partly_sunny: 'Partly sunny',
  cloudy: 'Cloudy',
  overcast: 'Quiet day',
};

export default function WeatherBar({ weather }) {
  if (!weather) {
    return (
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
        <p className="text-xs text-gray-500 uppercase tracking-wide">Lead weather</p>
        <p className="text-sm text-gray-500 mt-2">No data yet.</p>
      </div>
    );
  }
  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-100 p-5">
      <p className="text-xs text-gray-500 uppercase tracking-wide">Today's lead weather</p>
      <p className="text-2xl font-bold text-gray-900 mt-2 flex items-center gap-2">
        <span>{weather.emoji}</span>
        <span>{FORECAST_LABEL[weather.forecast] || weather.forecast}</span>
      </p>
      <p className="text-xs text-gray-500 mt-1">
        {weather.hot_leads_today} hot leads · {weather.red} red · {weather.orange} orange
      </p>
      {weather.seasonal_event && (
        <p className="text-xs text-gray-400 mt-2">📅 {weather.seasonal_event}</p>
      )}
      {weather.weekly_outlook && (
        <div className="flex gap-1 mt-3">
          {weather.weekly_outlook.map((d, i) => (
            <span key={i} title={d.date}>{d.emoji}</span>
          ))}
        </div>
      )}
    </div>
  );
}
