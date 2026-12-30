import { Link } from "../Link";

export function HowPage() {
  return (
    <main className="sheet how">
      <h1>Ruth never lies. She remembers what you give her.</h1>
      <p className="lead">
        Finish a call before you read on. This page gives the game away. <Link href="/">Go to the case</Link>
      </p>

      <h2>The real experiment</h2>
      <p>
        In a well-known study, people watched film of a car accident. Some were asked how fast the cars were
        going when they hit each other. Others were asked how fast they were going when they smashed
        into each other. The second group guessed speeds 20% higher. They were also more likely to
        remember broken glass that was never there.
      </p>
      <p>
        <a href="https://pmc.ncbi.nlm.nih.gov/articles/PMC4183265/">
          Lacy and Stark, The neuroscience of memory: implications for the courtroom, 2013
        </a>
      </p>

      <h2>What we made up</h2>
      <p>
        Ruth, the street and the van are fiction. We also made her far easier to sway than a real
        person. In real life a loaded question changes some memories in some people. With Ruth, the
        same questions always do the same damage, so you can see exactly what caused it.
      </p>

      <h2>How her memory works here</h2>
      <p>
        Every detail you slip into a question adds weight. A loaded word like “smashed” adds more
        than a plain “was there”. Saying it again adds more still. Things she saw clearly hold firm.
        Things she never noticed don't.
      </p>
      <p>
        An AI speaks for Ruth, but it doesn't decide what she believes. Fixed rules do that, and
        every sentence is checked before she says it. If you didn't plant it and she didn't see it,
        she can't say it.
      </p>

      <h2>How to ask better</h2>
      <table className="better">
        <thead>
          <tr>
            <th scope="col">Loaded</th>
            <th scope="col">Fair</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>What color was his hat?</td>
            <td>What was the driver wearing?</td>
          </tr>
          <tr>
            <td>How fast was it going when it smashed into the car?</td>
            <td>What happened when the van reached the car?</td>
          </tr>
          <tr>
            <td>Was there broken glass?</td>
            <td>What did you see on the road?</td>
          </tr>
          <tr>
            <td>Are you sure?</td>
            <td>Is there anything you'd like to change?</td>
          </tr>
        </tbody>
      </table>
      <p>
        Ask an open question first. Once Ruth has told you something in her own words, it is much
        harder to change.
      </p>

      <h2>Your call</h2>
      <p>
        We keep a scrambled version of your number, never the number itself. Recordings and
        transcripts are deleted after 30 days, or straight away if you press “Delete this call”.
      </p>
    </main>
  );
}
