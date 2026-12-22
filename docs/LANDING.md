# Landing page on Vercel

The landing page is the `site/` folder: one `index.html`, `style.css`, the fonts and the pictures. There is no build step and no JavaScript. About 5 minutes.

## Before you deploy: the two links

Two placeholders stand where the real links go. Replace them once the app and the video exist:

| Placeholder | Replace with | Where |
|---|---|---|
| `LIVE_URL` | The app's address, for example `https://yupana.streamlit.app` (keep `?tour=1` after it) | `site/index.html` ("Launch the app"), `README.md` ("Try it in 60 seconds"), and `DEVPOST.local.md` on your laptop |
| `VIDEO_URL` | The video's address, for example the YouTube link | `site/index.html` ("Watch the 3 minute video") |

`tests/test_site.py` checks that both buttons are there. It looks for the placeholder text, so after you replace them, change the two lines in `test_the_two_placeholders_are_where_the_launch_and_video_buttons_are` to the real links.

## Deploy

1. Open [vercel.com](https://vercel.com) and sign in with GitHub.
2. **Add New...** > **Project**.
3. Find `EstebanAnez/yupana` and press **Import**. The first time, allow Vercel to see the repository.
4. In **Configure Project**:
   - **Root Directory**: press **Edit**, choose `site`, press **Continue**.
   - **Framework Preset**: **Other**.
   - **Build and Output Settings**: leave **Build Command** and **Output Directory** empty. There is nothing to build.
5. Press **Deploy**. It takes under a minute.
6. For a clean address: the project's **Settings** > **General** > **Project Name**, set it to `yupana` (or another free name) and **Save**. The address becomes `https://yupana.vercel.app` if the name is free. Check it under **Settings** > **Domains**.

## Check it

- Open the address. The logo builds once, then the tagline, the two buttons and the tour GIF.
- Press **Launch the app**: the app opens with the tour.
- Paste the address into a chat or a post: the preview shows the social preview picture. It comes from the GitHub copy of `site/img/social-preview.png`, so it works before the Vercel address is known.

## Later

- Every push to `main` deploys the page again by itself.
- The eval table must say what the run files say: `tests/test_site.py` and `tests/test_readme.py` fail when a new run changes a number, until both pages are updated.
- The pictures in `site/img` are copies of the ones in `docs/` and `assets/brand/`, because Vercel serves only `site/`. A test fails when a source changes and its copy does not.
