import discord
from discord import app_commands
from discord.ext import commands
from datetime import datetime
import os
import psycopg2
import aiohttp
import random
import string

# ==========================================================
#                   KONFIGURACJA ID (POLACY RP)
# ==========================================================

# --- WERYFIKACJA ---
ID_KANAL_WERYFIKACJA = 1427558824855994482
ID_ROLA_ZWERYFIKOWANY = 1427558823425605728

# --- DOWÓD I POSTACIE ---
ID_KANAL_DOWOD_LOG = 1427558824855994484
ID_KANAL_ADMIN_USUN = 1427558824855994485
ID_ROLA_POSTAC_1 = 1581646180465643721
ID_ROLA_POSTAC_2 = 1427558823425605727

# --- POJAZDY ---
ID_KANAL_POJAZD_LOG = 1427558824855994486

# --- FRAKCJE / POLICJA ---
ID_ROLA_MANDAT = 1427558823425605729
ID_KANAL_MANDAT = 1427558825384345666
ID_KANAL_WYROK = 1427558825384345665

# --- MODERACJA / ADMINISTRACJA ---
ID_ROLA_BAN = 1427558823425605730
ID_KANAL_BAN = 1505624606831022156
ID_ROLA_ALARM = 1575569761306411100

# --- INNE ---
EMOJI_KASA = "💸"

# ==========================================================

# Baza słów do generowania zdań weryfikacyjnych Roblox
PHRASE_PARTS_1 = ["I ate", "My friend bought", "Someone found", "We saw", "A player delivered"]
PHRASE_PARTS_2 = ["two sweet pancakes", "three fresh apples", "a shiny coin", "four warm donuts"]
PHRASE_PARTS_3 = ["earlier today", "yesterday afternoon", "in the city center", "near the store"]

def generate_verification_phrase():
    return f"{random.choice(PHRASE_PARTS_1)} {random.choice(PHRASE_PARTS_2)} {random.choice(PHRASE_PARTS_3)}"

# --- API ROBLOX ---
async def get_roblox_user_info(roblox_input):
    clean_nick = str(roblox_input).replace("@", "").strip()
    async with aiohttp.ClientSession() as session:
        user_id = None
        if clean_nick.isdigit():
            user_id = int(clean_nick)
        else:
            async with session.post("https://users.roblox.com/v1/usernames/users", json={"usernames": [clean_nick], "excludeBannedUsers": False}) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if "data" in data and len(data["data"]) > 0:
                        user_id = data["data"][0]["id"]
                        clean_nick = data["data"][0]["name"]
        
        if not user_id:
            return None, None, None, None

        # Pobieranie miniatury
        avatar_url = None
        async with session.get(f"https://thumbnails.roblox.com/v1/users/avatar-headshot?userIds={user_id}&size=150x150&format=Png") as resp:
            if resp.status == 200:
                thumb_data = await resp.json()
                if "data" in thumb_data and thumb_data["data"]:
                    avatar_url = thumb_data["data"][0]["imageUrl"]

        # Pobieranie opisu (About me)
        about_me = ""
        async with session.get(f"https://users.roblox.com/v1/users/{user_id}") as resp:
            if resp.status == 200:
                profile_data = await resp.json()
                about_me = profile_data.get("description", "")

        return user_id, clean_nick, avatar_url, about_me

# --- POŁĄCZENIE Z BAZĄ DANYCH ---
def get_db_conn():
    return psycopg2.connect(os.getenv("DATABASE_URL"))

def init_db():
    conn = get_db_conn()
    cur = conn.cursor()
    cur.execute('''CREATE TABLE IF NOT EXISTS characters (
        id SERIAL PRIMARY KEY, user_id BIGINT, name TEXT, roblox TEXT, 
        origin TEXT, age TEXT, dreams TEXT)''')
    cur.execute('''CREATE TABLE IF NOT EXISTS vehicles (
        id SERIAL PRIMARY KEY, char_id INTEGER REFERENCES characters(id) ON DELETE CASCADE, 
        brand TEXT, plate TEXT, color TEXT)''')
    cur.execute('''CREATE TABLE IF NOT EXISTS economy (
        user_id BIGINT PRIMARY KEY, wallet BIGINT DEFAULT 0, 
        last_collect TIMESTAMP, last_work TIMESTAMP)''')
    conn.commit()
    cur.close()
    conn.close()

async def update_character_roles(member: discord.Member):
    conn = get_db_conn()
    cur = conn.cursor()
    cur.execute("SELECT count(*) FROM characters WHERE user_id = %s", (member.id,))
    count = cur.fetchone()[0]
    cur.close()
    conn.close()

    r1 = member.guild.get_role(ID_ROLA_POSTAC_1)
    r2 = member.guild.get_role(ID_ROLA_POSTAC_2)

    try:
        if count >= 1 and r1 and r1 not in member.roles:
            await member.add_roles(r1)
        elif count == 0 and r1 and r1 in member.roles:
            await member.remove_roles(r1)

        if count >= 2 and r2 and r2 not in member.roles:
            await member.add_roles(r2)
        elif count < 2 and r2 and r2 in member.roles:
            await member.remove_roles(r2)
    except:
        pass

# --- WERYFIKACJA: WIDOKI I MODALE ---

class RobloxVerifyCheckView(discord.ui.View):
    def __init__(self, roblox_input: str, expected_phrase: str):
        super().__init__(timeout=300)
        self.roblox_input = roblox_input
        self.expected_phrase = expected_phrase

    @discord.ui.button(label="Sprawdź", style=discord.ButtonStyle.success, emoji="🔍")
    async def check(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        _, _, avatar_url, about_me = await get_roblox_user_info(self.roblox_input)
        
        if self.expected_phrase.lower() in about_me.lower():
            role = interaction.guild.get_role(ID_ROLA_ZWERYFIKOWANY)
            if role:
                await interaction.user.add_roles(role)
            
            embed = discord.Embed(
                title="✅ WERYFIKACJA ZAKOŃCZONA",
                description="Twoje konto Roblox zostało pomyślnie powiązane! Otrzymałeś rolę Obywatela i dostęp do komend.",
                color=discord.Color.green()
            )
            if avatar_url:
                embed.set_thumbnail(url=avatar_url)
            self.stop()
            await interaction.followup.send(embed=embed, ephemeral=True)
        else:
            await interaction.followup.send(
                f"❌ W Twoim opisie 'About me' nie znaleziono wymaganego tekstu!\nUpewnij się, że wkleiłeś i zapisałeś:\n```\n{self.expected_phrase}\n```\nGdy zapiszesz zmiany na profilu Roblox, kliknij ponownie przycisk **Sprawdź**.",
                ephemeral=True
            )

class RobloxNickModal(discord.ui.Modal, title="Weryfikacja Konta Roblox"):
    roblox_nick = discord.ui.TextInput(label="Nick Roblox (ten z @)", placeholder="@TwójNick", required=True)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        user_id, clean_nick, avatar_url, _ = await get_roblox_user_info(self.roblox_nick.value)
        if not user_id:
            return await interaction.followup.send("❌ Nie znaleziono takiego profilu Roblox! Sprawdź pisownię i spróbuj ponownie.", ephemeral=True)

        phrase = generate_verification_phrase()
        embed = discord.Embed(
            title="Krok 2: Wklej frazę do profilu Roblox",
            description=(
                f"Wybrany profil: **{clean_nick}**\n\n"
                f"Wejdź na swój profil Roblox i w sekcji **About** (O mnie) wklej dokładnie poniższy tekst:\n"
                f"```\n{phrase}\n```\n"
                f"Gdy zapiszesz opis, kliknij przycisk **Sprawdź** poniżej."
            ),
            color=discord.Color.orange()
        )
        if avatar_url:
            embed.set_thumbnail(url=avatar_url)

        view = RobloxVerifyCheckView(clean_nick, phrase)
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)

class CaptchaStepView(discord.ui.View):
    def __init__(self, expected_code: str):
        super().__init__(timeout=180)
        self.expected_code = expected_code

    @discord.ui.button(label="Wpisz", style=discord.ButtonStyle.primary, emoji="✍️")
    async def type_code(self, interaction: discord.Interaction, button: discord.ui.Button):
        class CaptchaModal(discord.ui.Modal, title="Wpisz Kod Captcha"):
            kod_podglad = discord.ui.TextInput(label="Twój wygenerowany kod:", default=self.expected_code)
            kod_wpisany = discord.ui.TextInput(label="Przepisz kod dokładnie 1:1:", placeholder="Wpisz kod...", required=True)

            def __init__(self, correct_code):
                super().__init__()
                self.correct_code = correct_code

            async def on_submit(self, modal_int: discord.Interaction):
                if self.kod_wpisany.value.strip() == self.correct_code:
                    class OpenRobloxNickView(discord.ui.View):
                        @discord.ui.button(label="Podaj Nick Roblox", style=discord.ButtonStyle.success, emoji="🎮")
                        async def enter_roblox(self, i: discord.Interaction, b: discord.ui.Button):
                            await i.response.send_modal(RobloxNickModal())

                    await modal_int.response.send_message(
                        "✅ Kod Captcha prawidłowy! Kliknij poniższy przycisk, aby podać swój nick Roblox.",
                        view=OpenRobloxNickView(),
                        ephemeral=True
                    )
                else:
                    new_code = "".join(random.choices(string.ascii_letters + string.digits, k=6))
                    fail_embed = discord.Embed(
                        title="❌ Błędny kod!",
                        description=f"Nowy kod do przepisania to:\n# `{new_code}`\nKliknij przycisk **Wpisz** i spróbuj ponownie.",
                        color=discord.Color.red()
                    )
                    await modal_int.response.send_message(embed=fail_embed, view=CaptchaStepView(new_code), ephemeral=True)

        await interaction.response.send_modal(CaptchaModal(self.expected_code))

class VerificationInitView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Weryfikuj", style=discord.ButtonStyle.success, emoji="🛡️", custom_id="btn_weryfikuj_polacyrp")
    async def verify(self, interaction: discord.Interaction, button: discord.ui.Button):
        code = "".join(random.choices(string.ascii_letters + string.digits, k=6))
        embed = discord.Embed(
            title="🧩 Weryfikacja Anty-Bot",
            description=f"Twój unikalny kod Captcha:\n# `{code}`\nKliknij przycisk **Wpisz** i przepisz powyższy kod 1:1.",
            color=discord.Color.blue()
        )
        await interaction.response.send_message(embed=embed, view=CaptchaStepView(code), ephemeral=True)

# --- ADMIN VIEW (USUNIĘCIE POSTACI) ---
class AdminDeleteView(discord.ui.View):
    def __init__(self, user_id, char_id, char_name):
        super().__init__(timeout=None)
        self.user_id = user_id
        self.char_id = char_id
        self.char_name = char_name

    @discord.ui.button(label="Zaakceptuj", style=discord.ButtonStyle.success)
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        conn = get_db_conn(); cur = conn.cursor()
        cur.execute("DELETE FROM characters WHERE id = %s", (self.char_id,))
        conn.commit(); cur.close(); conn.close()
        
        try:
            guild = interaction.guild
            member = guild.get_member(self.user_id) or await guild.fetch_member(self.user_id)
            if member:
                await update_character_roles(member)
        except: pass

        user = await interaction.client.fetch_user(self.user_id)
        try:
            await user.send(f"✅ Twój wniosek o usunięcie postaci **{self.char_name}** na Polacy RP został zaakceptowany.")
        except: pass
        await interaction.response.edit_message(content=f"✅ Usunięto postać **{self.char_name}**.", view=None)

    @discord.ui.button(label="Odrzuć", style=discord.ButtonStyle.danger)
    async def reject(self, interaction: discord.Interaction, button: discord.ui.Button):
        user = await interaction.client.fetch_user(self.user_id)
        try:
            await user.send(f"❌ Twój wniosek o usunięcie postaci **{self.char_name}** na Polacy RP został odrzucony.")
        except: pass
        await interaction.response.edit_message(content=f"❌ Odrzucono wniosek o usunięcie **{self.char_name}**.", view=None)

# --- VIEW SYSTEMU AKTYWNOŚCI ---
class AktywnoscView(discord.ui.View):
    def __init__(self, sprawdzajacy: discord.Member, cel: int, notatka: str):
        super().__init__(timeout=None)
        self.sprawdzajacy = sprawdzajacy
        self.cel = cel
        self.notatka = notatka
        self.obecni = set()

    def generate_embed(self, zakonczony=False):
        embed = discord.Embed(
            title="🚨 CHECK AKTYWNOŚCI",
            description="Czas na małe sprawdzenie aktywności! Kliknij zielony przycisk poniżej, żeby dać znać, że jesteś.",
            color=discord.Color.red() if not zakonczony else discord.Color.green(),
            timestamp=datetime.now()
        )
        embed.add_field(
            name="📌 Instrukcja",
            value="│ • Kliknij Potwierdź Obecność, aby zameldować się na liście.\n│ • Ponowne kliknięcie wycofa Twoje potwierdzenie.\n│ • Check kończy się po zamknięciu przez sprawdzającego.",
            inline=False
        )
        embed.add_field(name="👤 Sprawdzający", value=self.sprawdzajacy.mention, inline=True)
        embed.add_field(name="🎯 Cel / Wymóg", value=str(self.cel), inline=True)
        
        if self.notatka:
            embed.add_field(name="📝 Notatka", value=self.notatka, inline=False)

        if self.obecni:
            confirmed_pings = ", ".join([f"<@{uid}>" for uid in self.obecni])
            embed.add_field(name=f"👥 Potwierdzili ({len(self.obecni)})", value=confirmed_pings, inline=False)
        else:
            embed.add_field(name="👥 Potwierdzili (0)", value="Nikt jeszcze nie potwierdził obecności.", inline=False)

        if zakonczony:
            embed.set_footer(text=f"🏁 Check zakończony • potwierdziło {len(self.obecni)} osób")
        else:
            embed.set_footer(text="Polacy RP • System Aktywności")
        return embed

    @discord.ui.button(label="Potwierdź Obecność", style=discord.ButtonStyle.success, custom_id="button_potwierdz_obecnosc")
    async def potwierdz(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id in self.obecni:
            self.obecni.remove(interaction.user.id)
            await interaction.response.send_message("❌ Wycofałeś swoje potwierdzenie obecności.", ephemeral=True)
        else:
            self.obecni.add(interaction.user.id)
            await interaction.response.send_message("✅ Potwierdziłeś swoją obecność!", ephemeral=True)
        await interaction.message.edit(embed=self.generate_embed(), view=self)

    @discord.ui.button(label="Zakończ Check", style=discord.ButtonStyle.danger, custom_id="button_zakoncz_check")
    async def zakoncz(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message("❌ Tylko administrator może zakończyć check!", ephemeral=True)
        self.clear_items()
        await interaction.response.edit_message(embed=self.generate_embed(zakonczony=True), view=self)
        self.stop()

# --- BOT ---
class MyBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=discord.Intents.all())
    async def setup_hook(self):
        init_db()
        self.add_view(VerificationInitView())
        await self.tree.sync()

bot = MyBot()

# --- KOMENDA /WERYFIKACJA ---
@bot.tree.command(name="weryfikacja", description="Wysyła oficjalny panel weryfikacyjny na kanał")
async def weryfikacja(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.administrator:
        return await interaction.response.send_message("❌ Ta komenda jest dostępna tylko dla Administratorów.", ephemeral=True)

    channel = interaction.guild.get_channel(ID_KANAL_WERYFIKACJA)
    if not channel:
        return await interaction.response.send_message("❌ Błąd: Nie znaleziono kanału weryfikacji o podanym ID.", ephemeral=True)

    embed = discord.Embed(
        title="System Weryfikacji Polacy RP",
        description="Kliknij poniżej by zweryfikować się",
        color=discord.Color.blue()
    )
    embed.set_footer(text="Polacy RP • Bezpieczeństwo")
    await channel.send(embed=embed, view=VerificationInitView())
    await interaction.response.send_message(f"✅ Panel weryfikacji został wysłany na {channel.mention}.", ephemeral=True)

# --- KOMENDA /DOWOD ---
@bot.tree.command(name="dowod", description="Zarządzaj swoimi kartami tożsamości")
@app_commands.choices(opcja=[
    app_commands.Choice(name="Stwórz Postać", value="stworz"),
    app_commands.Choice(name="Sprawdź Postacie", value="sprawdz"),
    app_commands.Choice(name="Usuń Postać", value="usun"),
    app_commands.Choice(name="Sprawdź Postacie Obywatela", value="sprawdz_innego")
])
async def dowod(interaction: discord.Interaction, opcja: app_commands.Choice[str], obywatel: discord.Member = None):
    # Weryfikacja roli
    verified_role = interaction.guild.get_role(ID_ROLA_ZWERYFIKOWANY)
    if verified_role and verified_role not in interaction.user.roles:
        return await interaction.response.send_message("❌ Musisz przejść weryfikację, aby uzyskać dostęp do komendy /dowod!", ephemeral=True)

    conn = get_db_conn(); cur = conn.cursor()
    
    if opcja.value in ["stworz", "sprawdz", "usun"] and obywatel is not None:
        cur.close(); conn.close()
        return await interaction.response.send_message("❌ Ta opcja dotyczy wyłącznie Ciebie!", ephemeral=True)
    
    target_user = obywatel if (opcja.value == "sprawdz_innego" and obywatel) else interaction.user
    
    if opcja.value == "stworz":
        cur.execute("SELECT count(*) FROM characters WHERE user_id = %s", (interaction.user.id,))
        if cur.fetchone()[0] >= 2:
            cur.close(); conn.close()
            return await interaction.response.send_message("❌ Posiadasz już maksymalny limit (2 postaci)!", ephemeral=True)
        
        class CreateModal(discord.ui.Modal, title="Tworzenie Postaci - Polacy RP"):
            imie = discord.ui.TextInput(label="Imię i nazwisko", placeholder="np. Jan Kowalski", required=True)
            roblox = discord.ui.TextInput(label="Nick Roblox (z @)", placeholder="@JanKowalski", required=True)
            poch = discord.ui.TextInput(label="Pochodzenie", placeholder="np. Polska, Warszawa", required=True)
            wiek = discord.ui.TextInput(label="Wiek postaci", placeholder="np. 25", required=True)
            marz = discord.ui.TextInput(label="Marzenia i Cechy", style=discord.TextStyle.paragraph, required=True)

            async def on_submit(self, modal_int: discord.Interaction):
                await modal_int.response.defer(ephemeral=True)
                clean_nick = self.roblox.value.replace("@", "").strip()
                _, final_nick, avatar_url, _ = await get_roblox_user_info(clean_nick)
                r_name = final_nick or clean_nick

                c = get_db_conn(); cu = c.cursor()
                cu.execute("INSERT INTO characters (user_id, name, roblox, origin, age, dreams) VALUES (%s,%s,%s,%s,%s,%s)",
                           (modal_int.user.id, self.imie.value, r_name, self.poch.value, self.wiek.value, self.marz.value))
                c.commit(); cu.close(); c.close()
                await update_character_roles(modal_int.user)

                log_chan = modal_int.guild.get_channel(ID_KANAL_DOWOD_LOG)
                if log_chan:
                    emb_log = discord.Embed(title="🪪 Nowy Dowód Tożsamości", color=discord.Color.blue(), timestamp=datetime.now())
                    emb_log.add_field(name="Obywatel", value=modal_int.user.mention, inline=False)
                    emb_log.add_field(name="Imię i nazwisko", value=self.imie.value, inline=True)
                    emb_log.add_field(name="Nick Roblox", value=r_name, inline=True)
                    emb_log.add_field(name="Pochodzenie", value=self.poch.value, inline=True)
                    emb_log.add_field(name="Wiek", value=self.wiek.value, inline=True)
                    emb_log.add_field(name="Marzenia", value=self.marz.value, inline=False)
                    if avatar_url:
                        emb_log.set_thumbnail(url=avatar_url)
                    emb_log.set_footer(text="Urząd Miasta • Polacy RP")
                    await log_chan.send(embed=emb_log)

                await modal_int.followup.send("✅ Karta tożsamości została pomyślnie utworzona!", ephemeral=True)

        cur.close(); conn.close()
        await interaction.response.send_modal(CreateModal())

    elif opcja.value in ["sprawdz", "sprawdz_innego"]:
        cur.execute("SELECT name, roblox, origin, age, dreams FROM characters WHERE user_id = %s", (target_user.id,))
        rows = cur.fetchall(); cur.close(); conn.close()
        if not rows:
            return await interaction.response.send_message(f"Brak utworzonych dowodów dla {target_user.display_name}.", ephemeral=True)
        
        embed = discord.Embed(title=f"🪪 Karty Postaci: {target_user.display_name}", color=discord.Color.blue())
        for r in rows:
            _, _, avatar_url, _ = await get_roblox_user_info(r[1])
            if avatar_url and not embed.thumbnail:
                embed.set_thumbnail(url=avatar_url)
            embed.add_field(name=f"👤 {r[0]}", value=f"• **Roblox:** `{r[1]}`\n• **Pochodzenie:** {r[2]}\n• **Wiek:** {r[3]}\n• **Marzenia:** {r[4]}", inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    elif opcja.value == "usun":
        cur.execute("SELECT id, name FROM characters WHERE user_id = %s", (interaction.user.id,))
        rows = cur.fetchall(); cur.close(); conn.close()
        
        if not rows:
            return await interaction.response.send_message("❌ Nie posiadasz żadnych postaci do usunięcia.", ephemeral=True)
        
        class DelSelect(discord.ui.Select):
            def __init__(self, options):
                super().__init__(placeholder="Wybierz postać, którą chcesz usunąć...", options=options)

            async def callback(self, sel_int: discord.Interaction):
                cid, cname = self.values[0].split("|")

                class ReasonModal(discord.ui.Modal, title="Wniosek o Usunięcie Postaci"):
                    reason = discord.ui.TextInput(label="Podaj powód usunięcia postaci", style=discord.TextStyle.paragraph, required=True)
                    def __init__(self, char_id, char_name):
                        super().__init__()
                        self.char_id = char_id
                        self.char_name = char_name

                    async def on_submit(self, modal_del_int: discord.Interaction):
                        admin_chan = modal_del_int.guild.get_channel(ID_KANAL_ADMIN_USUN)
                        if admin_chan:
                            msg = f"⚠️ **Wniosek o usunięcie postaci**\n**Gracz:** {modal_del_int.user.mention}\n**Postać:** {self.char_name}\n**Powód:** {self.reason.value}"
                            await admin_chan.send(content=msg, view=AdminDeleteView(modal_del_int.user.id, self.char_id, self.char_name))
                            await modal_del_int.response.send_message("✅ Wniosek o usunięcie został przekazany do Administracji.", ephemeral=True)
                        else:
                            await modal_del_int.response.send_message("❌ Błąd konfiguracji kanału administracyjnego.", ephemeral=True)

                await sel_int.response.send_modal(ReasonModal(int(cid), cname))

        options = [discord.SelectOption(label=r[1], value=f"{r[0]}|{r[1]}") for r in rows]
        view = discord.ui.View()
        view.add_item(DelSelect(options))
        await interaction.response.send_message("Wybierz tożsamość do usunięcia:", view=view, ephemeral=True)

# --- KOMENDA /POJAZD ---
@bot.tree.command(name="pojazd", description="Zarządzaj pojazdami swoich postaci")
@app_commands.choices(opcja=[
    app_commands.Choice(name="Rejestruj Pojazd", value="reg"),
    app_commands.Choice(name="Zmień Dane", value="edit"),
    app_commands.Choice(name="Sprawdź Pojazdy", value="list"),
    app_commands.Choice(name="Sprawdź Pojazdy Obywatela", value="list_innego")
])
async def pojazd(interaction: discord.Interaction, opcja: app_commands.Choice[str], obywatel: discord.Member = None):
    # Weryfikacja roli
    verified_role = interaction.guild.get_role(ID_ROLA_ZWERYFIKOWANY)
    if verified_role and verified_role not in interaction.user.roles:
        return await interaction.response.send_message("❌ Musisz przejść weryfikację, aby uzyskać dostęp do floty pojazdów!", ephemeral=True)

    conn = get_db_conn(); cur = conn.cursor()
    
    if opcja.value in ["reg", "edit", "list"] and obywatel is not None:
        cur.close(); conn.close()
        return await interaction.response.send_message("❌ Ta opcja dotyczy Twoich własnych pojazdów!", ephemeral=True)

    if opcja.value == "list_innego":
        if not obywatel:
            cur.close(); conn.close()
            return await interaction.response.send_message("❌ Wskaż obywatela, którego pojazdy chcesz sprawdzić!", ephemeral=True)
        cur.execute("SELECT id, name FROM characters WHERE user_id = %s", (obywatel.id,))
        chars = cur.fetchall()
        embed = discord.Embed(title=f"🚘 Flota Obywatela: {obywatel.display_name}", color=discord.Color.green())
        for cid, cname in chars:
            cur.execute("SELECT brand, plate, color FROM vehicles WHERE char_id = %s", (cid,))
            v_rows = cur.fetchall()
            v_txt = "\n".join([f"• 🚗 **{v[0]}** | Rej: `{v[1]}` | Kolor: {v[2]}" for v in v_rows]) if v_rows else "Brak przypisanych aut."
            embed.add_field(name=f"Właściciel: {cname}", value=v_txt, inline=False)
        cur.close(); conn.close()
        return await interaction.response.send_message(embed=embed, ephemeral=True)

    cur.execute("SELECT id, name FROM characters WHERE user_id = %s", (interaction.user.id,))
    chars = cur.fetchall()
    if not chars:
        cur.close(); conn.close()
        return await interaction.response.send_message("❌ Najpierw musisz stworzyć postać komendą `/dowod`!", ephemeral=True)

    if opcja.value == "reg":
        class RegModal(discord.ui.Modal, title="Rejestracja Nowego Pojazdu"):
            m = discord.ui.TextInput(label="Marka i model", placeholder="np. Audi RS6", required=True)
            r = discord.ui.TextInput(label="Tablica rejestracyjna", placeholder="np. KR 12345", required=True)
            k = discord.ui.TextInput(label="Kolor lakieru", placeholder="np. Czarny", required=True)

            def __init__(self, cid, cname):
                super().__init__()
                self.cid = cid
                self.cname = cname

            async def on_submit(self, modal_veh_int: discord.Interaction):
                c = get_db_conn(); cu = c.cursor()
                cu.execute("INSERT INTO vehicles (char_id, brand, plate, color) VALUES (%s,%s,%s,%s)", 
                           (self.cid, self.m.value, self.r.value.upper(), self.k.value))
                c.commit(); cu.close(); c.close()
                
                log_chan = modal_veh_int.guild.get_channel(ID_KANAL_POJAZD_LOG)
                if log_chan:
                    emb_log = discord.Embed(title="🚘 Rejestracja Nowego Pojazdu", color=discord.Color.green(), timestamp=datetime.now())
                    emb_log.add_field(name="Właściciel", value=modal_veh_int.user.mention, inline=False)
                    emb_log.add_field(name="Postać", value=self.cname, inline=True)
                    emb_log.add_field(name="Model", value=self.m.value, inline=True)
                    emb_log.add_field(name="Rejestracja", value=self.r.value.upper(), inline=True)
                    emb_log.add_field(name="Kolor", value=self.k.value, inline=True)
                    emb_log.set_footer(text="Wydział Komunikacji • Polacy RP")
                    await log_chan.send(embed=emb_log)
                
                await modal_veh_int.response.send_message(f"✅ Pojazd **{self.m.value}** [`{self.r.value.upper()}`] został pomyślnie zarejestrowany na **{self.cname}**!", ephemeral=True)

        class SelectCharForCar(discord.ui.Select):
            def __init__(self, options):
                super().__init__(placeholder="Wybierz postać, na którą rejestrujesz auto...", options=options)
            async def callback(self, sel_i: discord.Interaction):
                cid, cname = self.values[0].split("|")
                await sel_i.response.send_modal(RegModal(int(cid), cname))

        v = discord.ui.View()
        v.add_item(SelectCharForCar([discord.SelectOption(label=r[1], value=f"{r[0]}|{r[1]}") for r in chars]))
        cur.close(); conn.close()
        await interaction.response.send_message("Wybierz tożsamość dla pojazdu:", view=v, ephemeral=True)

    elif opcja.value == "edit":
        cur.execute("SELECT v.id, v.brand, v.plate FROM vehicles v JOIN characters c ON v.char_id = c.id WHERE c.user_id = %s", (interaction.user.id,))
        vehs = cur.fetchall()
        if not vehs:
            cur.close(); conn.close()
            return await interaction.response.send_message("❌ Nie posiadasz zarejestrowanych pojazdów do edycji.", ephemeral=True)

        class EditModal(discord.ui.Modal, title="Edycja Danych Pojazdu"):
            nr = discord.ui.TextInput(label="Nowa Rejestracja (pozostaw puste aby nie zmieniać)", required=False)
            nk = discord.ui.TextInput(label="Nowy Kolor (pozostaw puste aby nie zmieniać)", required=False)
            def __init__(self, vid):
                super().__init__()
                self.vid = vid

            async def on_submit(self, modal_e_int: discord.Interaction):
                c = get_db_conn(); cu = c.cursor()
                if self.nr.value:
                    cu.execute("UPDATE vehicles SET plate = %s WHERE id = %s", (self.nr.value.upper(), self.vid))
                if self.nk.value:
                    cu.execute("UPDATE vehicles SET color = %s WHERE id = %s", (self.nk.value, self.vid))
                c.commit(); cu.close(); c.close()
                await modal_e_int.response.send_message("✅ Dane pojazdu zostały pomyślnie zaktualizowane.", ephemeral=True)

        class EditSel(discord.ui.Select):
            def __init__(self, options):
                super().__init__(placeholder="Wybierz auto do zmiany danych...", options=options)
            async def callback(self, sel_e_int: discord.Interaction):
                await sel_e_int.response.send_modal(EditModal(int(self.values[0])))

        v = discord.ui.View()
        v.add_item(EditSel([discord.SelectOption(label=f"{r[1]} [{r[2]}]", value=str(r[0])) for r in vehs]))
        cur.close(); conn.close()
        await interaction.response.send_message("Wybierz auto do edycji:", view=v, ephemeral=True)

    elif opcja.value == "list":
        embed = discord.Embed(title="🚘 Twoje Zarejestrowane Pojazdy", color=discord.Color.blue())
        for cid, cname in chars:
            cur.execute("SELECT brand, plate, color FROM vehicles WHERE char_id = %s", (cid,))
            v_rows = cur.fetchall()
            v_txt = "\n".join([f"• 🚗 **{v[0]}** | Rej: `{v[1]}` | Kolor: {v[2]}" for v in v_rows]) if v_rows else "Brak pojazdów."
            embed.add_field(name=f"Postać: {cname}", value=v_txt, inline=False)
        cur.close(); conn.close()
        await interaction.response.send_message(embed=embed, ephemeral=True)

# --- KOMENDA /MANDAT ---
@bot.tree.command(name="mandat", description="Wystawia mandat obywatelowi")
async def mandat(interaction: discord.Interaction, wystawiajacy: discord.Member, otrzymujacy: discord.Member):
    if interaction.guild.get_role(ID_ROLA_MANDAT) not in interaction.user.roles:
        return await interaction.response.send_message("❌ Brak wymaganych uprawnień służb.", ephemeral=True)

    class MModal(discord.ui.Modal, title="Wystawianie Mandatu"):
        k = discord.ui.TextInput(label="Kwota grzywny (ZŁ)")
        p = discord.ui.TextInput(label="Powód mandatu", style=discord.TextStyle.paragraph)

        async def on_submit(self, modal_m_int: discord.Interaction):
            try:
                kwota_val = int(self.k.value)
            except:
                return await modal_m_int.response.send_message("❌ Nieprawidłowa kwota.", ephemeral=True)
            
            conn = get_db_conn(); cur = conn.cursor()
            cur.execute("INSERT INTO economy (user_id, wallet) VALUES (%s, 0) ON CONFLICT DO NOTHING", (otrzymujacy.id,))
            cur.execute("UPDATE economy SET wallet = wallet - %s WHERE user_id = %s", (kwota_val, otrzymujacy.id))
            conn.commit(); cur.close(); conn.close()
            
            e = discord.Embed(title="🚨 MANDAT KARNY", color=discord.Color.red(), timestamp=datetime.now())
            e.add_field(name="Funkcjonariusz", value=wystawiajacy.mention, inline=True)
            e.add_field(name="Obywatel", value=otrzymujacy.mention, inline=True)
            e.add_field(name="Kwota", value=f"{kwota_val:,} ZŁ".replace(",", " "), inline=False)
            e.add_field(name="Powód", value=f"```{self.p.value}```", inline=False)
            e.set_footer(text="Komenda Policji • Polacy RP")
            await modal_m_int.guild.get_channel(ID_KANAL_MANDAT).send(content=f"{otrzymujacy.mention}", embed=e)
            await modal_m_int.response.send_message(f"✅ Wystawiono mandat na kwotę {kwota_val} ZŁ.", ephemeral=True)

    await interaction.response.send_modal(MModal())

# --- KOMENDA /WYROK ---
@bot.tree.command(name="wyrok", description="Wystawia oficjalny wyrok obywatelowi")
async def wyrok(interaction: discord.Interaction, wystawiajacy: discord.Member, otrzymujacy: discord.Member):
    if interaction.guild.get_role(ID_ROLA_MANDAT) not in interaction.user.roles: 
        return await interaction.response.send_message("❌ Brak wymaganych uprawnień służb.", ephemeral=True)

    class WyrokModal(discord.ui.Modal, title="Wystawianie Wyroku Sądowego"):
        k = discord.ui.TextInput(label="Kara Pieniężna (ZŁ)")
        m = discord.ui.TextInput(label="Czas odsiadki (Miesiące)")
        z = discord.ui.TextInput(label="Zarzuty", style=discord.TextStyle.paragraph)

        async def on_submit(self, modal_w_int: discord.Interaction):
            try: kwota_val = int(self.k.value)
            except: return await modal_w_int.response.send_message("❌ Nieprawidłowa kwota kary.", ephemeral=True)
            
            try: miesiace_val = int(self.m.value)
            except: return await modal_w_int.response.send_message("❌ Nieprawidłowa liczba miesięcy.", ephemeral=True)

            conn = get_db_conn(); cur = conn.cursor()
            cur.execute("INSERT INTO economy (user_id, wallet) VALUES (%s, 0) ON CONFLICT DO NOTHING", (otrzymujacy.id,))
            cur.execute("UPDATE economy SET wallet = wallet - %s WHERE user_id = %s", (kwota_val, otrzymujacy.id))
            conn.commit(); cur.close(); conn.close()

            e = discord.Embed(title="🚨 WYROK SĄDOWY / WIĘZIENNY", color=discord.Color.red(), timestamp=datetime.now())
            e.add_field(name="Funkcjonariusz / Sędzia", value=wystawiajacy.mention, inline=True)
            e.add_field(name="Skazany Obywatel", value=otrzymujacy.mention, inline=True)
            e.add_field(name="Kara Pieniężna", value=f"{kwota_val:,} ZŁ".replace(",", " "), inline=True)
            e.add_field(name="Czas kary", value=f"{miesiace_val} miesięcy", inline=True)
            e.add_field(name="Zarzuty", value=f"```\n{self.z.value}\n```", inline=False)
            e.set_footer(text="Wymiar Sprawiedliwości • Polacy RP")

            channel = modal_w_int.guild.get_channel(ID_KANAL_WYROK)
            if channel:
                await channel.send(content=f"{otrzymujacy.mention}", embed=e)
                await modal_w_int.response.send_message(f"✅ Wyrok dla {otrzymujacy.display_name} został sporządzony.", ephemeral=True)
            else:
                await modal_w_int.response.send_message("❌ Błąd konfiguracji kanału wyroków.", ephemeral=True)

    await interaction.response.send_modal(WyrokModal())

# --- KOMENDA /AKTYWNOSC ---
@bot.tree.command(name="aktywnosc", description="Rozpoczyna nowe sprawdzenie aktywności (Check)")
@app_commands.describe(cel="Wymagana liczba osób do osiągnięcia celu", notatka="Dodatkowa notatka do checku")
async def aktywnosc(interaction: discord.Interaction, cel: int, notatka: str = None):
    if not interaction.user.guild_permissions.administrator:
        return await interaction.response.send_message("❌ Ta komenda jest dostępna wyłącznie dla Administratorów.", ephemeral=True)

    view = AktywnoscView(sprawdzajacy=interaction.user, cel=cel, notatka=notatka)
    embed = view.generate_embed()
    await interaction.response.send_message(embed=embed, view=view)

# --- KOMENDA /BAN ---
@bot.tree.command(name="ban", description="Rejestruje blokadę konta Roblox")
async def ban(interaction: discord.Interaction):
    if interaction.guild.get_role(ID_ROLA_BAN) not in interaction.user.roles:
        return await interaction.response.send_message("❌ Brak uprawnień do rejestrowania blokad.", ephemeral=True)

    class BModal(discord.ui.Modal, title="Rejestracja Blokady"):
        n = discord.ui.TextInput(label="Nick Roblox")
        z = discord.ui.TextInput(label="Powód blokady")
        i = discord.ui.TextInput(label="Czas trwania (np. 3 dni, Perm)")
        d = discord.ui.TextInput(label="Dowody", required=False)

        async def on_submit(self, modal_b_int: discord.Interaction):
            e = discord.Embed(title="🔨 Nowa Blokada Serwerowa", color=discord.Color.dark_red(), timestamp=datetime.now())
            e.add_field(name="👤 Roblox", value=self.n.value, inline=True)
            e.add_field(name="👮 Wystawił", value=modal_b_int.user.mention, inline=True)
            e.add_field(name="⏳ Czas", value=self.i.value, inline=True)
            e.add_field(name="📝 Powód", value=self.z.value, inline=False)
            if self.d.value:
                e.add_field(name="🔗 Dowody", value=self.d.value, inline=False)
            e.set_footer(text="System Blokad • Polacy RP")
            await modal_b_int.guild.get_channel(ID_KANAL_BAN).send(embed=e)
            await modal_b_int.response.send_message("✅ Zarejestrowano blokadę.", ephemeral=True)

    await interaction.response.send_modal(BModal())

# --- KOMENDA /ALARM ---
@bot.tree.command(name="alarm", description="Wysyła wiadomość DM do wszystkich osób z określoną rolą")
@app_commands.describe(wiadomosc="Treść wiadomości alarmowej")
async def alarm(interaction: discord.Interaction, wiadomosc: str):
    if not interaction.user.guild_permissions.administrator:
        return await interaction.response.send_message("❌ Ta komenda jest dostępna wyłącznie dla Administratorów.", ephemeral=True)

    await interaction.response.defer(ephemeral=True)
    
    rola = interaction.guild.get_role(ID_ROLA_ALARM)
    if not rola:
        return await interaction.followup.send("❌ Nie znaleziono określonej roli alarmu.", ephemeral=True)

    wyslane = 0
    for member in rola.members:
        if member.bot:
            continue
        try:
            await member.send(f"🚨 **ALARM POLACY RP:**\n\n{wiadomosc}")
            wyslane += 1
        except:
            pass

    await interaction.followup.send(f"✅ Pomyślnie wysłano wiadomość do {wyslane} obywateli z rolą {rola.mention}.", ephemeral=True)

@bot.event
async def on_ready():
    await bot.change_presence(status=discord.Status.online, activity=discord.CustomActivity(name="Polacy RP"))
    print(f"✅ Bot Polacy RP zalogowany jako {bot.user}")

bot.run(os.getenv("DISCORD"))
