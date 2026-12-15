"""Fetch only the single referenced historical archive, not live odds."""
import hashlib
from pathlib import Path
from urllib.request import urlopen
PIN='0ed423b68eb6bc2fc9015e0f07cabccc033f8dc3'
SHA='562758674b746ac616b35c20e9d1ac328c3657b06db34fdf11a09d256377284a'
URL=f'https://raw.githubusercontent.com/qqyg000/lottery-football/{PIN}/src/main/resources/data/historical_odds_data.csv'
if __name__=='__main__':
    dest=Path('historical_odds_data.csv')
    if dest.exists():
        if hashlib.sha256(dest.read_bytes()).hexdigest()!=SHA:raise ValueError('已有同名文件但校验不一致；为避免覆盖，先改名')
    else:
        with urlopen(URL,timeout=45) as r: data=r.read(8_000_000)
        if hashlib.sha256(data).hexdigest()!=SHA:raise ValueError('下载与回测使用的文件不一致')
        dest.write_bytes(data)
    print(dest)
