from io import BytesIO
import json
import xml.etree.ElementTree as ET
import re
import os
from mutagen.mp3 import MP3
from mutagen.id3 import ID3, APIC, TIT2
from PIL import Image
import wget
import requests

URL = "https://feed.podbean.com/legendsofavantris/feed.xml"
NUM = re.compile(r'\d+')
ONESHOT = re.compile(r'one.*?shot', re.I)
ONESHOT_NUM = re.compile(r'part (\d+|one|two|three|four|five|six|seven|eight|nine|ten)', re.I)
PATH = "Podcasts"

class Podcast:
    file_url: str
    image_url: str
    title: str
    campaign: str
    episode: int

    def __init__(self, file: str, image: str, title: str):
        self.file_url = file
        self.image_url = image

        if ONESHOT.search(title) is not None:
            self.parse_oneshot(title)
        else:
            self.parse_regular(title)

    def parse_oneshot(self, title: str) -> None:
        parts = title.split(" | ")

        match len(parts):
            case 2:
                self.title = parts[0].split(":")[0]
                self.campaign = parts[0].split(":")[0]
                self.episode = 1
            case 3:
                self.title = parts[0].split(":")[0]
                self.campaign = parts[0].split(":")[0]
                self.episode = 1

        part = ONESHOT_NUM.search(title)
        if part is not None:
            try:
                self.episode = int(part.group(1))
            except ValueError:
                match part.group(1).lower():
                    case "one":
                        self.episode = 1
                    case "two":
                        self.episode = 2
                    case "three":
                        self.episode = 3
                    case "four":
                        self.episode = 4
                    case "five":
                        self.episode = 5
                    case "six":
                        self.episode = 6
                    case "seven":
                        self.episode = 7
                    case "eight":
                        self.episode = 8
                    case "nine":
                        self.episode = 9

        self.campaign = re.sub(r"\[.*?\]", "", self.campaign).strip()

        print(f"Warning: Parsing One-Shot '{title}'. Tagging may be incomplete.")

    def parse_regular(self, title: str) -> None:
        try:
            parts = re.split(r"\s*\|\s*", title)
            match len(parts):
                case 4:
                    self.campaign, e, _, self.title = parts
                    self.episode = int(NUM.search(e).group()) # type: ignore
                case 3:
                    self.campaign, e, self.title = parts
                    result = NUM.search(e) # type: ignore
                    if result is None:
                        self.episode = 0
                    else:
                        self.episode = int(result.group())
                case 2:
                    self.campaign, self.title = parts
                    self.episode = 1
        except Exception: # pylint: disable=W0718
            self.campaign = "null"
            self.episode = 0
            self.title = title
            print(f"[Regular] Warning: Could not parse title, {title}")

        self.campaign = re.sub(r"\[.*?\]", "", self.campaign).strip()

    def __str__(self) -> str:
        return f"{self.title} | {self.campaign} | {self.episode}"

def main():
    campaign = {}
    if not os.path.isfile("data.json"):
        loadRSS(URL)

        casts = parseXML()

        campaign = organize(casts)
    else:
        with open("data.json", "r", encoding="UTF-8") as f:
            data = f.read()
            campaign = json.loads(data)

    menu(campaign)

def menu(campaign):
    i = 1
    l = []
    for camp in campaign:
        print(f"{i}. {camp}")
        l.append(camp)
        i += 1

    choice = input("Select a campaign: ")

    paign = campaign[l[int(choice)-1]]

    print(f"{l[int(choice)-1]} | Total episodes: {len(paign)}")
    episode_start = int(input("Start episode: "))
    episode_end = int(input("End episode: "))

    for i in range(episode_start, episode_end+1):
        download(paign[i-1])

def download_process_thumbnail(url: str):
    response = requests.get(url, timeout=5)
    response.raise_for_status()

    image = Image.open(BytesIO(response.content))
    image = image.convert("RGB")

    image.thumbnail(
        (300, 300),
        Image.Resampling.LANCZOS
    )

    output = BytesIO()
    image.save(
        output,
        format="JPEG",
        quality=88,
        optimize=True
    )

    return output.getvalue()

def download(data: dict):
    file_name = data["file_url"].split("/")[-1]
    download_path = os.path.join(PATH, data["campaign"])

    if not os.path.exists(PATH):
        os.mkdir(PATH)

    if not os.path.exists(download_path):
        os.mkdir(download_path)

    full_path = os.path.join(download_path, file_name)

    if os.path.exists(full_path):
        print(f"File: {full_path} already exists. Skipping.")
        return

    print(f"Downloading {data["file_url"]}")
    wget.download(data["file_url"], full_path)

    image_data = download_process_thumbnail(data["image_url"])

    # Load MP3 tags
    audio = MP3(full_path, ID3=ID3)

    if audio.tags is None:
        audio.add_tags()

    audio.tags.delall("APIC") # type: ignore
    audio.tags.add( # type: ignore
        APIC(
            encoding=0,
            mime="image/jpeg",
            type=3,
            desc="",
            data=image_data
        )
    )

    audio.tags.delall("TIT2") # type: ignore
    audio.tags.add( # type: ignore
        TIT2(
            encoding=0,
            text=data["title"]
        )
    )

    audio.save()

def organize(casts: list[Podcast]):
    campaigns: dict[str, list[Podcast]] = {}

    for cast in casts:
        campaign = cast.campaign
        if campaign not in campaigns:
            campaigns[campaign] = [cast]
        else:
            campaigns[campaign].append(cast)

    def serialize(obj):
        return vars(obj)

    data = json.dumps(campaigns, default=serialize, indent=4)
    with open("data.json", "w", encoding="UTF-8") as f:
        f.write(data)

    return json.loads(data)

def loadRSS(url: str):
    if not os.path.isfile('cache.xml'):
        resp = requests.get(url, timeout=5)

        with open('cache.xml', 'wb') as f:
            f.write(resp.content)

def parseXML():
    ns = {'itunes': "http://www.itunes.com/dtds/podcast-1.0.dtd"}

    root = ET.parse('cache.xml').getroot()

    casts: list[Podcast] = []

    default_image = root.find('./channel/itunes:image', ns).get("href") # type: ignore

    # iterate news items
    for cast in root.findall('./channel/item'):
        cast_link = cast.find("enclosure", ns).get('url') # type: ignore

        cast_image = default_image
        img = cast.find("itunes:image", ns)
        if img is not None:
            cast_image = img.get('href')

        cast_title = cast.find("itunes:title", ns).text # type: ignore

        casts.append(Podcast(cast_link, cast_image, cast_title)) # type: ignore

    return casts

if __name__ == "__main__":
    main()
