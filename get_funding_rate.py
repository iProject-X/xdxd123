import requests
import json
from datetime import datetime

def get_funding_rates(min_threshold=0.1, max_threshold=4.0):
    """
    Получает текущие funding rate для всех активных бессрочных контрактов на Binance

    Args:
        min_threshold: Минимальное абсолютное значение funding rate для отображения (по умолчанию 0.1%)
        max_threshold: Максимальное абсолютное значение funding rate для отображения (по умолчанию 4.0%)
    """
    url = "https://fapi.binance.com/fapi/v1/premiumIndex"

    try:
        response = requests.get(url)
        response.raise_for_status()
        data = response.json()

        print("=" * 90)
        print(f"Binance Futures - Значимые Funding Rates (>{min_threshold}% и <{max_threshold}%)")
        print(f"Время получения: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 90)
        print(f"{'Символ':<15} {'Funding Rate':<18} {'Следующий funding':<20} {'Тип':<15}")
        print("-" * 90)

        # Фильтруем и сортируем по абсолютному значению funding rate
        filtered_data = []
        for item in data:
            funding_rate = float(item.get('lastFundingRate', 0))
            funding_rate_pct = abs(funding_rate * 100)

            # Фильтр: показываем только значения в диапазоне
            if min_threshold <= funding_rate_pct <= max_threshold:
                filtered_data.append(item)

        sorted_data = sorted(filtered_data, key=lambda x: abs(float(x.get('lastFundingRate', 0))), reverse=True)

        for item in sorted_data:
            symbol = item.get('symbol', 'N/A')
            funding_rate = float(item.get('lastFundingRate', 0))
            funding_rate_pct = funding_rate * 100  # Конвертируем в проценты
            next_funding_time = int(item.get('nextFundingTime', 0))

            # Определяем тип позиции для профита
            if funding_rate_pct < 0:
                position_type = "Long платит Short"
            else:
                position_type = "Short платит Long"

            # Конвертируем timestamp в читаемый формат
            if next_funding_time:
                next_funding_dt = datetime.fromtimestamp(next_funding_time / 1000)
                next_funding_str = next_funding_dt.strftime('%H:%M:%S')
            else:
                next_funding_str = 'N/A'

            print(f"{symbol:<15} {funding_rate_pct:>+.4f}%{'':<11} {next_funding_str:<20} {position_type:<15}")

        print("=" * 90)
        print(f"Найдено контрактов с значимым funding rate: {len(sorted_data)} из {len(data)}")

    except requests.exceptions.RequestException as e:
        print(f"Ошибка при запросе к API: {e}")
    except Exception as e:
        print(f"Произошла ошибка: {e}")

def get_funding_rate_for_symbol(symbol):
    """
    Получает funding rate для конкретного символа
    """
    url = f"https://fapi.binance.com/fapi/v1/premiumIndex?symbol={symbol}"

    try:
        response = requests.get(url)
        response.raise_for_status()
        data = response.json()

        funding_rate = float(data.get('lastFundingRate', 0))
        funding_rate_pct = funding_rate * 100
        next_funding_time = int(data.get('nextFundingTime', 0))

        if next_funding_time:
            next_funding_dt = datetime.fromtimestamp(next_funding_time / 1000)
            next_funding_str = next_funding_dt.strftime('%Y-%m-%d %H:%M:%S')
        else:
            next_funding_str = 'N/A'

        print(f"\nSymbol: {symbol}")
        print(f"Current Funding Rate: {funding_rate_pct:+.4f}%")
        print(f"Next Funding Time: {next_funding_str}")

    except requests.exceptions.RequestException as e:
        print(f"Ошибка при запросе к API: {e}")
    except Exception as e:
        print(f"Произошла ошибка: {e}")

if __name__ == "__main__":
    # Получаем все funding rates
    get_funding_rates()

    # Пример для конкретного символа
    # get_funding_rate_for_symbol("BTCUSDT")
