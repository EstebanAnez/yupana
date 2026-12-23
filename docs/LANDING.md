# Landing page on Vercel

The landing page is the `site/` folder: one `index.html`, `style.css`, the fonts and the pictures. There is no build step and no JavaScript. About 5 minutes.

## Before you deploy: the two links

The app's link is filled in (Dec 22): `https://yupana.streamlit.app/?tour=1`, and the landing page is at `https://yupana-analyst.vercel.app`. One placeholder is left, for the video:

| Placeholder | Replace with | Where |
|---|---|---|
| `VIDEO_URL` | The video's address, for example the YouTube link | `site/index.html` ("Watch the 3 minute video") |

Until the link is in, the video button is hidden (a rule in `site/style.css` that matches only the placeholder), so nobody clicks into a 404; pasting the link brings it back.

`tests/test_site.py` checks both buttons. It looks for `VIDEO_URL`, so when you put the video's link in, change that line in `test_the_launch_button_opens_the_app_on_its_tour_and_the_video_waits_for_its_link` to the real link and take `VIDEO_URL` out of `PLACEHOLDERS`.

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
